import base64
import hashlib
import ipaddress
import logging
import secrets
import socket
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urlparse

import requests

from odoo import api, fields, models, release
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

# HMRC hosts: (API host, web host where the user signs in to grant access)
HOSTS = {
    'sandbox': ('https://test-api.service.hmrc.gov.uk', 'https://test-www.tax.service.gov.uk'),
    'production': ('https://api.service.hmrc.gov.uk', 'https://www.tax.service.gov.uk'),
}
SCOPE = 'read:vat write:vat'
ACCEPT = 'application/vnd.hmrc.1.0+json'
TIMEOUT = 30
PRODUCT_NAME = 'Odoo Mates MTD VAT'


def _percent(value):
    return quote(str(value), safe='')


def _key_values(pairs):
    """HMRC key-value structure: keys and values percent encoded, separators not."""
    return '&'.join('%s=%s' % (_percent(key), _percent(value)) for key, value in pairs)


def _is_public(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved)


class OmL10nUkMtdConnection(models.Model):
    """The link of a company to HMRC for Making Tax Digital: the HMRC application the user registered on the
    HMRC Developer Hub (client id and secret, never shipped by Odoo Mates), the environment, and the OAuth tokens
    HMRC gives when a user of the company grants access. Readable by accounting administrators only; the secret
    and the tokens are encrypted in the database."""
    _name = 'om.l10n.uk.mtd.connection'
    _description = 'HMRC MTD Connection'
    _check_company_auto = True

    _company_uniq = models.Constraint('UNIQUE(company_id)', "A company has one HMRC connection.")

    name = fields.Char(related='company_id.name')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 ondelete='cascade')
    environment = fields.Selection(
        [('sandbox', 'Sandbox (test)'), ('production', 'Production')], default='sandbox', required=True,
        help="Sandbox for tests with HMRC test users; production once HMRC approved your application.")
    client_id = fields.Char(string='Client ID', help="Client ID of your own application on the HMRC Developer Hub.")
    client_secret = fields.Char(string='Client Secret', compute='_compute_client_secret',
                                inverse='_inverse_client_secret',
                                help="Client secret of your own HMRC application. Stored encrypted, never shown "
                                     "again.")
    client_secret_set = fields.Boolean(compute='_compute_client_secret')
    client_secret_enc = fields.Char(groups=fields.NO_ACCESS, copy=False)
    access_token_enc = fields.Char(groups=fields.NO_ACCESS, copy=False)
    refresh_token_enc = fields.Char(groups=fields.NO_ACCESS, copy=False)
    token_expiry = fields.Datetime(string='Access Valid Until', readonly=True, copy=False)
    connected_on = fields.Datetime(readonly=True, copy=False)
    connected_by = fields.Many2one('res.users', readonly=True, copy=False)
    oauth_state = fields.Char(groups=fields.NO_ACCESS, copy=False)
    state = fields.Selection([('disconnected', 'Not Connected'), ('connected', 'Connected')],
                             compute='_compute_state')
    redirect_uri = fields.Char(string='Redirect URI', compute='_compute_redirect_uri',
                               help="Add this redirect URI to your application on the HMRC Developer Hub.")
    vendor_public_ip = fields.Char(
        string='Server Public IP',
        help="Public IP address of this Odoo server (or of its load balancer), sent to HMRC in the fraud "
             "prevention headers. Left empty, it is found from the host name of the web base URL.")
    header_check = fields.Text(string='Last Header Check', readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Access, secret and tokens
    # ------------------------------------------------------------------

    def _mtd_check_manager(self):
        if not self.env.user.has_group('account.group_account_manager') and not self.env.su:
            raise AccessError(self.env._("Only accounting administrators can use the HMRC connection."))

    @api.model
    def _mtd_fernet(self):
        from cryptography.fernet import Fernet  # noqa: PLC0415
        secret = self.env['ir.config_parameter'].sudo().get_str('database.secret') or ''
        key = base64.urlsafe_b64encode(hashlib.sha256(('om_l10n_uk_mtd:%s' % secret).encode()).digest())
        return Fernet(key)

    @api.model
    def _mtd_encrypt(self, value):
        return self._mtd_fernet().encrypt(value.encode()).decode() if value else False

    @api.model
    def _mtd_decrypt(self, value):
        if not value:
            return ''
        try:
            return self._mtd_fernet().decrypt(value.encode()).decode()
        except Exception:  # noqa: BLE001
            # a database restored with another secret: the user connects again
            return ''

    def _compute_client_secret(self):
        for connection in self:
            connection.client_secret = False
            connection.client_secret_set = bool(connection.sudo().client_secret_enc)

    def _inverse_client_secret(self):
        for connection in self:
            if connection.client_secret:
                connection.sudo().client_secret_enc = self._mtd_encrypt(connection.client_secret)

    def _mtd_secret(self):
        self.ensure_one()
        return self._mtd_decrypt(self.sudo().client_secret_enc)

    @api.depends('token_expiry')
    def _compute_state(self):
        for connection in self:
            connection.state = 'connected' if connection.sudo().refresh_token_enc else 'disconnected'

    @api.depends('company_id')
    def _compute_redirect_uri(self):
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url') or ''
        for connection in self:
            connection.redirect_uri = base_url.rstrip('/') + '/om_l10n_uk_mtd/oauth/callback'

    @api.model
    def _mtd_for_company(self, company):
        connection = self.sudo().search([('company_id', '=', company.root_id.id)], limit=1) or \
            self.sudo().search([('company_id', '=', company.id)], limit=1)
        if not connection:
            raise UserError(self.env._(
                "%(company)s is not connected to HMRC: set up the HMRC connection in the Accounting settings.",
                company=company.name))
        return connection.sudo(False)

    # ------------------------------------------------------------------
    # OAuth 2.0 (authorization code)
    # ------------------------------------------------------------------

    def _mtd_hosts(self):
        self.ensure_one()
        return HOSTS[self.environment]

    def _mtd_authorize_url(self):
        """The HMRC page where a user of the company signs in and grants the application access to its VAT."""
        self.ensure_one()
        self._mtd_check_manager()
        if not self.client_id or not self.sudo().client_secret_enc:
            raise UserError(self.env._("Enter the client ID and secret of your HMRC application first."))
        state = secrets.token_urlsafe(24)
        self.sudo().oauth_state = state
        return '%s/oauth/authorize?%s' % (self._mtd_hosts()[1], urlencode({
            'response_type': 'code', 'client_id': self.client_id, 'scope': SCOPE, 'state': state,
            'redirect_uri': self.redirect_uri,
        }))

    def action_connect(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': '/om_l10n_uk_mtd/connect?connection_id=%s' % self.id,
                'target': 'self'}

    def action_disconnect(self):
        self._mtd_check_manager()
        self.sudo().write({'access_token_enc': False, 'refresh_token_enc': False, 'token_expiry': False,
                           'connected_on': False, 'connected_by': False})
        return True

    def _mtd_store_tokens(self, payload):
        self.ensure_one()
        values = {
            'access_token_enc': self._mtd_encrypt(payload['access_token']),
            'token_expiry': fields.Datetime.now() + timedelta(seconds=int(payload.get('expires_in') or 14400)),
        }
        if payload.get('refresh_token'):
            values['refresh_token_enc'] = self._mtd_encrypt(payload['refresh_token'])
        self.sudo().write(values)

    def _mtd_token_request(self, data):
        self.ensure_one()
        data = {**data, 'client_id': self.client_id, 'client_secret': self._mtd_secret()}
        try:
            response = requests.post('%s/oauth/token' % self._mtd_hosts()[0], data=data, timeout=TIMEOUT)
        except requests.RequestException as error:
            raise UserError(self.env._("HMRC cannot be reached: %(error)s", error=error)) from error
        if response.status_code != 200:
            raise UserError(self.env._("HMRC refused the access: %(error)s", error=self._mtd_error_text(response)))
        return response.json()

    def _mtd_oauth_callback(self, state, code):
        """Exchange the authorization code HMRC sent back for the tokens."""
        self.ensure_one()
        self._mtd_check_manager()
        expected = self.sudo().oauth_state
        if not expected or not state or not secrets.compare_digest(expected, state):
            raise UserError(self.env._("The answer of HMRC does not match the connection request: connect again."))
        payload = self._mtd_token_request({'grant_type': 'authorization_code', 'code': code,
                                           'redirect_uri': self.redirect_uri})
        self._mtd_store_tokens(payload)
        self.sudo().write({'oauth_state': False, 'connected_on': fields.Datetime.now(),
                           'connected_by': self.env.user.id})

    def _mtd_refresh(self):
        self.ensure_one()
        refresh_token = self._mtd_decrypt(self.sudo().refresh_token_enc)
        if not refresh_token:
            raise UserError(self.env._("The HMRC access of %(company)s has ended: connect again.",
                                       company=self.company_id.name))
        try:
            payload = self._mtd_token_request({'grant_type': 'refresh_token', 'refresh_token': refresh_token})
        except UserError:
            self.sudo().write({'access_token_enc': False, 'refresh_token_enc': False, 'token_expiry': False})
            raise
        self._mtd_store_tokens(payload)

    def _mtd_access_token(self):
        self.ensure_one()
        if not self.token_expiry or self.token_expiry <= fields.Datetime.now() + timedelta(seconds=60):
            self._mtd_refresh()
        return self._mtd_decrypt(self.sudo().access_token_enc)

    # ------------------------------------------------------------------
    # Fraud prevention headers (connection method WEB_APP_VIA_SERVER)
    # ------------------------------------------------------------------

    def _mtd_vendor_ip(self):
        self.ensure_one()
        if self.vendor_public_ip:
            return self.vendor_public_ip.strip()
        host = urlparse(self.env['ir.config_parameter'].sudo().get_str('web.base.url') or '').hostname
        try:
            address = socket.gethostbyname(host) if host else ''
        except OSError:
            address = ''
        return address if _is_public(address) else ''

    def _mtd_multi_factor(self, user):
        """TOTP when the user signs in with two-factor authentication (Odoo auth_totp), else empty.
        UNCONFIRMED: an empty value when the user signs in with a password only."""
        if 'totp_enabled' in user._fields and user.sudo().totp_enabled:
            reference = hashlib.sha256(('%s:%s' % (self.env.cr.dbname, user.id)).encode()).hexdigest()
            stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
            return _key_values([('type', 'TOTP'), ('timestamp', stamp), ('unique-reference', reference)])
        return ''

    def _mtd_fraud_headers(self, client_info, server_info):
        """The 16 fraud prevention headers of a web application via server, from what the browser of the user
        reported (``client_info``: user_agent, device_id, screens [{width, height, scaling_factor,
        colour_depth}], window_width, window_height, timezone) and what the server saw (``server_info``:
        public_ip, public_port).

        UNCONFIRMED: headers without data (no multi-factor authentication, no licence, a private network) are
        sent empty."""
        self.ensure_one()
        client_info = client_info or {}
        server_info = server_info or {}
        user = self.env.user
        client_ip = server_info.get('public_ip') or ''
        if not _is_public(client_ip):
            client_ip = ''
        vendor_ip = self._mtd_vendor_ip()
        screens = ','.join(_key_values([
            ('width', int(screen.get('width') or 0)), ('height', int(screen.get('height') or 0)),
            ('scaling-factor', screen.get('scaling_factor') or 1), ('colour-depth', int(screen.get('colour_depth') or 24)),
        ]) for screen in client_info.get('screens') or [])
        module = self.env['ir.module.module'].sudo().search([('name', '=', 'om_l10n_uk_mtd')], limit=1)
        return {
            'Gov-Client-Connection-Method': 'WEB_APP_VIA_SERVER',
            'Gov-Client-Browser-JS-User-Agent': client_info.get('user_agent') or '',
            'Gov-Client-Device-ID': client_info.get('device_id') or '',
            'Gov-Client-Multi-Factor': self._mtd_multi_factor(user),
            'Gov-Client-Public-IP': client_ip,
            'Gov-Client-Public-IP-Timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z',
            'Gov-Client-Public-Port': str(server_info.get('public_port') or '') if client_ip else '',
            'Gov-Client-Screens': screens,
            'Gov-Client-Timezone': client_info.get('timezone') or '',
            'Gov-Client-User-IDs': _key_values([('odoo', user.login)]),
            'Gov-Client-Window-Size': _key_values([('width', int(client_info.get('window_width') or 0)),
                                                   ('height', int(client_info.get('window_height') or 0))]),
            'Gov-Vendor-Forwarded': _key_values([('by', vendor_ip), ('for', client_ip)]) if vendor_ip and client_ip
            else '',
            'Gov-Vendor-License-IDs': '',
            'Gov-Vendor-Product-Name': _percent(PRODUCT_NAME),
            'Gov-Vendor-Public-IP': vendor_ip,
            'Gov-Vendor-Version': _key_values([('odoo', release.version),
                                               ('om_l10n_uk_mtd', module.latest_version or '')]),
        }

    # ------------------------------------------------------------------
    # API calls
    # ------------------------------------------------------------------

    @api.model
    def _mtd_error_text(self, response):
        try:
            payload = response.json()
        except ValueError:
            return '%s %s' % (response.status_code, (response.text or '')[:300])
        if isinstance(payload, dict):
            parts = ['%s: %s' % (payload.get('code') or response.status_code, payload.get('message') or
                                 payload.get('error_description') or payload.get('error') or '')]
            for error in payload.get('errors') or []:
                parts.append('%s: %s' % (error.get('code'), error.get('message')))
            return '; '.join(parts)
        return str(payload)[:300]

    def _mtd_call(self, method, path, client_info=None, server_info=None, params=None, body=None):
        """A call to the HMRC API with the access token and the fraud prevention headers; (status, payload)."""
        self.ensure_one()
        self._mtd_check_manager()
        url = self._mtd_hosts()[0] + path
        for attempt in (1, 2):
            headers = {'Accept': ACCEPT, 'Authorization': 'Bearer %s' % self._mtd_access_token(),
                       **self._mtd_fraud_headers(client_info, server_info)}
            if body is not None:
                headers['Content-Type'] = 'application/json'
            try:
                response = requests.request(method, url, params=params, json=body, headers=headers, timeout=TIMEOUT)
            except requests.RequestException as error:
                raise UserError(self.env._("HMRC cannot be reached: %(error)s", error=error)) from error
            if response.status_code == 401 and attempt == 1:
                # the access token was revoked or expired early: refresh it once
                self._mtd_refresh()
                continue
            break
        if response.status_code >= 400:
            raise UserError(self.env._("HMRC answered: %(error)s", error=self._mtd_error_text(response)))
        try:
            payload = response.json() if response.content else {}
        except ValueError:
            payload = {}
        return response.status_code, payload

    @api.model
    def _mtd_vrn(self, company):
        vat = (company.vat or '').upper().replace(' ', '')
        for prefix in ('GB', 'XI'):
            if vat.startswith(prefix):
                vat = vat[len(prefix):]
        if not vat.isdigit() or len(vat) != 9:
            raise UserError(self.env._("%(company)s needs a 9-digit UK VAT registration number.",
                                       company=company.name))
        return vat

    def _mtd_run(self, operation, res_id, client_info, server_info):
        """Run an operation asked from the browser (with its fraud prevention data); return the record to show
        afterwards (model, id)."""
        self.ensure_one()
        if operation == 'obligations':
            self.env['om.l10n.uk.mtd.obligation']._mtd_sync(self, client_info, server_info)
            return 'om.l10n.uk.mtd.obligation', False
        if operation == 'liabilities':
            self.env['om.l10n.uk.mtd.liability']._mtd_sync(self, client_info, server_info)
            return 'om.l10n.uk.mtd.liability', False
        if operation == 'test_headers':
            self._mtd_test_headers(client_info, server_info)
            return self._name, self.id
        vat_return = self.env['om.l10n.uk.vat.return'].browse(int(res_id or 0)).exists()
        if not vat_return:
            raise UserError(self.env._("The VAT return does not exist any more."))
        if operation == 'submit':
            vat_return._mtd_submit(self, client_info, server_info)
        elif operation == 'view':
            vat_return._mtd_view(self, client_info, server_info)
        else:
            raise UserError(self.env._("Unknown operation."))
        return vat_return._name, vat_return.id

    def _mtd_test_headers(self, client_info, server_info):
        """Sandbox only: the HMRC check of the fraud prevention headers this server sends."""
        self.ensure_one()
        if self.environment != 'sandbox':
            raise UserError(self.env._("HMRC checks the fraud prevention headers in the sandbox only."))
        _status, payload = self._mtd_call('GET', '/test/fraud-prevention-headers/validate', client_info,
                                          server_info)
        lines = [str(payload.get('message') or payload.get('code') or '')]
        for kind in ('errors', 'warnings'):
            for item in payload.get(kind) or []:
                lines.append('%s - %s: %s' % (kind[:-1].upper(), ', '.join(item.get('headers') or []),
                                              item.get('message')))
        self.sudo().header_check = '%s\n%s' % (fields.Datetime.to_string(fields.Datetime.now()), '\n'.join(lines))

    def _mtd_browser_action(self, operation, res_id=False):
        """Most HMRC calls go through a page that collects the browser data the fraud prevention headers need,
        then runs the operation."""
        self.ensure_one()
        self._mtd_check_manager()
        query = urlencode({'op': operation, 'res_id': res_id or '', 'connection_id': self.id})
        return {'type': 'ir.actions.act_url', 'url': '/om_l10n_uk_mtd/run?%s' % query, 'target': 'self'}

    def action_retrieve_obligations(self):
        return self._mtd_browser_action('obligations')

    def action_retrieve_liabilities(self):
        return self._mtd_browser_action('liabilities')

    def action_test_headers(self):
        return self._mtd_browser_action('test_headers')
