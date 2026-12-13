import hashlib
import json
import logging
import re
import secrets as pysecrets
import time
from urllib.parse import urlencode

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..lib.backup_crypto import DecryptionError
from . import backup_backends_cloud  # noqa: F401 (registers the other backends)
from .backup_backends import BACKENDS, GOOGLE_AUTH_URL, GOOGLE_SCOPE, GOOGLE_TOKEN_URL, BackendError
from .backup_common import check_not_neutralized, secret_box, sign_token

_logger = logging.getLogger(__name__)

SECRET_FIELDS = ('sftp_password', 'sftp_private_key', 'sftp_key_passphrase', 's3_secret_key',
                 'gdrive_client_secret', 'gdrive_refresh_token', 'webdav_password', 'cloud_client_secret',
                 'cloud_refresh_token', 'azure_account_key', 'azure_sas_token', 'gcs_key_json')

# Odoo Mates Google app for the one-button connect. Empty until the app and its redirect page
# are registered; each value can also be set with the system parameter of the same key.
ODOOMATES_GOOGLE_CLIENT_ID = ''
ODOOMATES_GOOGLE_REDIRECT_URL = ''
ODOOMATES_GOOGLE_TOKEN_URL = ''
GOOGLE_CALLBACK_PATH = '/om_database_backup/google/callback'

# Dropbox and OneDrive: same design as Google. The Odoo Mates apps are not registered yet: each
# value can be set with the system parameter om_database_backup.<provider>_<key>
# (client_id, redirect_url, token_url).
ODOOMATES_CLOUD_APPS = {
    'dropbox': {'client_id': '', 'redirect_url': '', 'token_url': ''},
    'onedrive': {'client_id': '', 'redirect_url': '', 'token_url': ''},
}
CLOUD_PROVIDERS = {
    'dropbox': {
        'name': 'Dropbox',
        'auth_url': 'https://www.dropbox.com/oauth2/authorize',
        'token_url': 'https://api.dropboxapi.com/oauth2/token',
        'scope': 'account_info.read files.metadata.read files.content.read files.content.write',
        'extra': {'token_access_type': 'offline'},
        'callback': '/om_database_backup/dropbox/callback',
    },
    'onedrive': {
        'name': 'OneDrive',
        'auth_url': 'https://login.microsoftonline.com/%(tenant)s/oauth2/v2.0/authorize',
        'token_url': 'https://login.microsoftonline.com/%(tenant)s/oauth2/v2.0/token',
        'scope': {'app': 'offline_access User.Read Files.ReadWrite.AppFolder',
                  'all': 'offline_access User.Read Files.ReadWrite'},
        'extra': {'response_mode': 'query', 'prompt': 'select_account'},
        'callback': '/om_database_backup/onedrive/callback',
    },
}


class OmBackupDestination(models.Model):
    _name = 'om.backup.destination'
    _description = 'Backup Destination'
    _inherit = ['om.backup.protected.mixin']
    _order = 'config_id, sequence, id'

    _om_backup_free_fields = frozenset({'name', 'sequence'})

    config_id = fields.Many2one('om.backup.config', string='Configuration', required=True, ondelete='cascade',
                                index=True)
    name = fields.Char(required=True, default='Destination')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection([
        ('local', 'Local or mounted folder'),
        ('sftp', 'SFTP'),
        ('s3', 'S3-compatible storage'),
        ('gdrive', 'Google Drive'),
        ('webdav', 'WebDAV (Nextcloud, ownCloud, NAS)'),
        ('dropbox', 'Dropbox'),
        ('onedrive', 'OneDrive'),
        ('azure', 'Azure Blob Storage'),
        ('gcs', 'Google Cloud Storage (service account)'),
    ], string='Type', required=True, default='local')

    # local
    local_path = fields.Char(string='Folder', help="Absolute folder on the server; a NAS or network drive "
                                                    "mounted on the server works too.")
    # sftp
    sftp_host = fields.Char(string='Host')
    sftp_port = fields.Integer(string='Port', default=22)
    sftp_user = fields.Char(string='User')
    sftp_auth = fields.Selection([('password', 'Password'), ('key', 'SSH key')], string='Login with',
                                 default='password')
    sftp_path = fields.Char(string='Remote Folder', default='odoo-backups')
    sftp_host_key = fields.Char(string='Host Key', readonly=True, copy=False,
                                help="Fingerprint of the server, stored by the first connection test and "
                                     "checked on every connection after.")
    sftp_host_key_type = fields.Char(string='Host Key Type', readonly=True, copy=False)
    # s3
    s3_endpoint = fields.Char(string='Endpoint URL', help="e.g. https://s3.eu-central-1.amazonaws.com, "
                                                          "https://s3.us-west-004.backblazeb2.com, "
                                                          "https://<account>.r2.cloudflarestorage.com")
    s3_region = fields.Char(string='Region', default='us-east-1')
    s3_bucket = fields.Char(string='Bucket')
    s3_prefix = fields.Char(string='Folder (prefix)', default='odoo-backups')
    s3_access_key = fields.Char(string='Access Key')
    s3_path_style = fields.Boolean(string='Path-style URLs', default=True,
                                   help="Bucket in the path (endpoint/bucket/file). Untick for "
                                        "bucket.endpoint addressing.")
    s3_object_lock = fields.Boolean(
        string='Delete Protection (Object Lock)',
        help="Each backup is locked on the storage for the number of days below: nobody can delete or change it "
             "before, not even with the access key (ransomware, mistakes). The bucket must have been created with "
             "Object Lock. The retention keeps a locked backup until its lock ends.")
    s3_lock_days = fields.Integer(string='Locked For (days)', default=30)
    s3_lock_mode = fields.Selection([
        ('GOVERNANCE', 'Governance (an account with a special permission can still remove it)'),
        ('COMPLIANCE', 'Compliance (nobody can remove it before the end, not even the bucket owner)'),
    ], string='Lock Mode', default='GOVERNANCE')
    # webdav
    webdav_url = fields.Char(string='Folder Address',
                             help="WebDAV address of the folder, e.g. "
                                  "https://cloud.example.com/remote.php/dav/files/<user>/odoo-backups (Nextcloud), "
                                  "https://nas.example.com:5006/odoo-backups (Synology)")
    webdav_user = fields.Char(string='WebDAV User')
    webdav_read_back = fields.Boolean(
        string='Read Back After Upload',
        help="Download each backup again and compare its SHA-256. WebDAV servers give no checksum of their own, "
             "so without this only the size is checked. Doubles the traffic.")
    # dropbox and onedrive
    cloud_auth_mode = fields.Selection([
        ('odoomates', 'One button (Odoo Mates app)'),
        ('own', 'My own app'),
    ], string='App', default='own')
    cloud_client_id = fields.Char(string='App Key / Client ID')
    cloud_folder = fields.Char(string='Folder in the Account', default='odoo-backups')
    cloud_account = fields.Char(string='Account', readonly=True, copy=False)
    cloud_redirect_uri = fields.Char(compute='_compute_cloud_redirect_uri', string='Sign-in Redirect URI')
    cloud_connected = fields.Boolean(compute='_compute_secrets_set', string='Connected')
    onedrive_tenant = fields.Char(string='Tenant', default='common',
                                  help="\"common\" for personal and work accounts, or your Microsoft 365 tenant id.")
    onedrive_access = fields.Selection([
        ('app', 'App folder only (Apps/<app name>)'),
        ('all', 'All my files (folder below)'),
    ], string='Access', default='app')
    oauth_state_hash = fields.Char(copy=False, groups='base.group_system')
    oauth_state_expiry = fields.Float(copy=False, groups='base.group_system')
    # azure
    azure_account = fields.Char(string='Storage Account')
    azure_container = fields.Char(string='Container')
    azure_prefix = fields.Char(string='Blob Folder (prefix)', default='odoo-backups')
    azure_endpoint = fields.Char(string='Blob Endpoint URL',
                                 help="Leave empty for https://<account>.blob.core.windows.net.")
    azure_auth = fields.Selection([('key', 'Account key'), ('sas', 'SAS token')], string='Sign In With',
                                  default='sas')
    # google cloud storage
    gcs_bucket = fields.Char(string='Cloud Storage Bucket')
    gcs_prefix = fields.Char(string='Object Folder (prefix)', default='odoo-backups')
    # google drive
    gdrive_auth_mode = fields.Selection([
        ('odoomates', 'One button (Odoo Mates app)'),
        ('own', 'My own Google app'),
    ], string='Google App', default=lambda self: 'odoomates' if self._odoomates_google_client_id() else 'own')
    gdrive_client_id = fields.Char(string='Client ID')
    gdrive_folder_name = fields.Char(string='Drive Folder', default='Odoo Backups')
    gdrive_folder_id = fields.Char(readonly=True, copy=False)
    gdrive_account = fields.Char(string='Google Account', readonly=True, copy=False)
    gdrive_state_hash = fields.Char(copy=False, groups='base.group_system')
    gdrive_state_expiry = fields.Float(copy=False, groups='base.group_system')
    gdrive_redirect_uri = fields.Char(compute='_compute_gdrive_redirect_uri', string='Redirect URI')

    # retention, kept per destination
    keep_daily = fields.Integer(string='Daily Backups (days)', default=7,
                                help="Every backup of the last N days is kept.")
    keep_weekly = fields.Boolean(string='Weekly Backups', default=True,
                                 help="From the start of the previous month up to the daily backups: the last "
                                      "backup of each week.")
    keep_monthly = fields.Integer(string='Monthly Backups (months)', default=12,
                                  help="Before that: the last backup of each month for N months, 0 = forever.")

    # secrets: write-only fields, stored encrypted with the server key in secrets_enc
    secrets_enc = fields.Text(copy=False, groups='base.group_system')
    secrets_set = fields.Char(compute='_compute_secrets_set', string='Stored Secrets')
    sftp_password = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets', string='Password')
    sftp_private_key = fields.Text(compute='_compute_secrets', inverse='_inverse_secrets', string='Private Key')
    sftp_key_passphrase = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                                      string='Key Passphrase')
    s3_secret_key = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets', string='Secret Key')
    gdrive_client_secret = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                                       string='Client Secret')
    gdrive_refresh_token = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                                       string='Refresh Token')
    gdrive_connected = fields.Boolean(compute='_compute_secrets_set')
    webdav_password = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets', string='WebDAV Password',
                                  help="For Nextcloud, an app password (Settings > Security).")
    cloud_client_secret = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                                      string='App Secret / Client Secret')
    cloud_refresh_token = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets',
                                      string='Account Refresh Token')
    azure_account_key = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets', string='Account Key')
    azure_sas_token = fields.Char(compute='_compute_secrets', inverse='_inverse_secrets', string='SAS Token',
                                  help="Container SAS with read, write, delete and list permissions.")
    gcs_key_json = fields.Text(compute='_compute_secrets', inverse='_inverse_secrets',
                               string='Service Account Key (JSON)')

    last_test_date = fields.Datetime(readonly=True, copy=False)
    last_test_ok = fields.Boolean(readonly=True, copy=False)
    last_test_message = fields.Char(readonly=True, copy=False)
    last_good_date = fields.Datetime(compute='_compute_last_good', string='Last Good Backup')
    history_ids = fields.One2many('om.backup.history', 'destination_id')

    _keep_daily_positive = models.Constraint('CHECK(keep_daily >= 1)', "Keep at least one day of daily backups.")
    _keep_monthly_positive = models.Constraint('CHECK(keep_monthly >= 0)', "Monthly backups cannot be negative.")
    _lock_days_positive = models.Constraint('CHECK(s3_lock_days >= 1)', "Lock backups for at least one day.")

    # --- secrets -----------------------------------------------------------------------------

    def _secret_values(self):
        self.ensure_one()
        raw = self.sudo().secrets_enc
        return json.loads(raw) if raw else {}

    def _get_secret(self, name):
        token = self._secret_values().get(name)
        if not token:
            return ''
        try:
            return secret_box().decrypt(token, 'om.backup.destination:%d:%s' % (self.id, name))
        except DecryptionError as e:
            raise UserError(str(e)) from None

    def _set_secret(self, name, value):
        values = self._secret_values()
        if value:
            values[name] = secret_box().encrypt(value, 'om.backup.destination:%d:%s' % (self.id, name))
        else:
            values.pop(name, None)
        self._om_backup_system_write({'secrets_enc': json.dumps(values) if values else False})

    def _compute_secrets(self):
        for name in SECRET_FIELDS:
            self[name] = False

    def _inverse_secrets(self):
        for record in self:
            for name in SECRET_FIELDS:
                value = record[name]
                if value:
                    record._set_secret(name, value)

    @api.depends('secrets_enc')
    def _compute_secrets_set(self):
        labels = dict((name, self._fields[name].string) for name in SECRET_FIELDS)
        for record in self:
            names = list(record._secret_values()) if record.id else []
            record.secrets_set = ', '.join(labels[n] for n in SECRET_FIELDS if n in names)
            record.gdrive_connected = 'gdrive_refresh_token' in names
            record.cloud_connected = 'cloud_refresh_token' in names

    def _compute_last_good(self):
        for record in self:
            good = record.history_ids.filtered(lambda h: h.state == 'done')
            record.last_good_date = max(good.mapped('end_date')) if good else False

    @api.depends('gdrive_auth_mode')
    def _compute_gdrive_redirect_uri(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        for record in self:
            if record.gdrive_auth_mode == 'own':
                record.gdrive_redirect_uri = base_url.rstrip('/') + GOOGLE_CALLBACK_PATH
            else:
                record.gdrive_redirect_uri = self._odoomates_google('redirect_url', ODOOMATES_GOOGLE_REDIRECT_URL)

    @api.depends('kind', 'cloud_auth_mode')
    def _compute_cloud_redirect_uri(self):
        base_url = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        for record in self:
            provider = CLOUD_PROVIDERS.get(record.kind)
            if not provider:
                record.cloud_redirect_uri = False
            elif record.cloud_auth_mode == 'own':
                record.cloud_redirect_uri = base_url + provider['callback']
            else:
                record.cloud_redirect_uri = self._odoomates_app(record.kind, 'redirect_url')

    @api.onchange('kind')
    def _onchange_kind_cloud_app(self):
        for record in self:
            if record.kind in CLOUD_PROVIDERS and record._odoomates_app(record.kind, 'client_id'):
                record.cloud_auth_mode = 'odoomates'

    @api.constrains('kind', 'cloud_folder', 'onedrive_tenant')
    def _check_cloud_values(self):
        for record in self:
            if record.kind == 'onedrive' and not re.match(r'^[A-Za-z0-9.-]+$', record.onedrive_tenant or ''):
                raise UserError(self.env._("The OneDrive tenant is \"common\" or a tenant id or domain."))
            if record.kind in ('dropbox', 'onedrive') and '..' in (record.cloud_folder or ''):
                raise UserError(self.env._("The folder cannot contain \"..\"."))

    # --- writes made by the module --------------------------------------------------------------

    def _store_cloud_refresh_token(self, token):
        self._set_secret('cloud_refresh_token', token)

    def _store_host_key(self, fingerprint, key_type):
        self._om_backup_system_write({'sftp_host_key': fingerprint, 'sftp_host_key_type': key_type})

    def _store_google_folder(self, folder_id):
        self._om_backup_system_write({'gdrive_folder_id': folder_id})

    def write(self, vals):
        if {'sftp_host', 'sftp_port'} & set(vals) and 'sftp_host_key' not in vals:
            vals = dict(vals, sftp_host_key=False, sftp_host_key_type=False)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_stored_backups(self):
        if self.env['om.backup.history'].sudo().search_count([('destination_id', 'in', self.ids),
                                                              ('state', '=', 'done')], limit=1):
            raise UserError(self.env._(
                "This destination still holds backups listed in the history: archive it instead."))

    # --- backend -----------------------------------------------------------------------------

    def _backend(self):
        self.ensure_one()
        return BACKENDS[self.kind](self)

    def action_test_connection(self):
        check_not_neutralized(self.env)
        for record in self:
            try:
                message = record._backend().test()
                ok = True
            except (BackendError, OSError, UserError) as e:
                message, ok = str(e), False
            except Exception as e:
                _logger.info("Backup destination test failed", exc_info=True)
                message, ok = '%s: %s' % (type(e).__name__, e), False
            record._om_backup_system_write({
                'last_test_date': fields.Datetime.now(), 'last_test_ok': ok, 'last_test_message': message[:500]})
        if len(self) == 1:
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'type': 'success' if self.last_test_ok else 'danger',
                           'title': self.env._("Connection test"), 'message': self.last_test_message,
                           'sticky': not self.last_test_ok,
                           'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
            }
        return True

    # --- Google Drive connect ----------------------------------------------------------------

    @api.model
    def _odoomates_google(self, key, default):
        return self.env['ir.config_parameter'].sudo().get_param('om_database_backup.google_' + key) or default

    @api.model
    def _odoomates_google_client_id(self):
        return self._odoomates_google('client_id', ODOOMATES_GOOGLE_CLIENT_ID)

    def _google_app(self):
        self.ensure_one()
        if self.gdrive_auth_mode == 'own':
            if not self.gdrive_client_id:
                raise UserError(self.env._("Enter the Client ID and Client Secret of your Google app."))
            return {'client_id': self.gdrive_client_id, 'client_secret': self._get_secret('gdrive_client_secret'),
                    'token_url': GOOGLE_TOKEN_URL, 'redirect_uri': self.gdrive_redirect_uri}
        client_id = self._odoomates_google_client_id()
        redirect = self._odoomates_google('redirect_url', ODOOMATES_GOOGLE_REDIRECT_URL)
        token_url = self._odoomates_google('token_url', ODOOMATES_GOOGLE_TOKEN_URL)
        if not (client_id and redirect and token_url):
            raise UserError(self.env._(
                "The one-button Google Drive connection is not available yet. Choose \"My own Google app\" "
                "and enter the Client ID and secret of a Google Cloud app."))
        return {'client_id': client_id, 'client_secret': '', 'token_url': token_url, 'redirect_uri': redirect}

    def _google_authorize_url(self):
        """Start the Google sign-in. The state is signed by the server and tied to this
        destination, this user and a one-time nonce stored as a hash."""
        self.ensure_one()
        if self.kind != 'gdrive':
            raise UserError(self.env._("This destination is not a Google Drive destination."))
        app = self._google_app()
        nonce = pysecrets.token_urlsafe(24)
        expiry = time.time() + 900
        self._om_backup_system_write({
            'gdrive_state_hash': hashlib.sha256(nonce.encode()).hexdigest(), 'gdrive_state_expiry': expiry})
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        state = sign_token('google', {
            'd': self.id, 'u': self.env.uid, 'db': self.env.cr.dbname, 'n': nonce, 'exp': int(expiry),
            'r': base_url.rstrip('/') + GOOGLE_CALLBACK_PATH,
        })
        return GOOGLE_AUTH_URL + '?' + urlencode({
            'client_id': app['client_id'], 'redirect_uri': app['redirect_uri'], 'response_type': 'code',
            'scope': GOOGLE_SCOPE, 'access_type': 'offline', 'prompt': 'consent', 'include_granted_scopes': 'false',
            'state': state,
        })

    def _google_check_state(self, payload):
        """One-time check of the nonce of a signed state (signature already verified)."""
        self.ensure_one()
        record = self.sudo()
        stored = record.gdrive_state_hash
        ok = bool(stored) and record.gdrive_state_expiry >= time.time() and (
            hashlib.sha256((payload.get('n') or '').encode()).hexdigest() == stored)
        self._om_backup_system_write({'gdrive_state_hash': False, 'gdrive_state_expiry': 0})
        return ok

    def _google_finish(self, code):
        import requests
        self.ensure_one()
        check_not_neutralized(self.env)
        app = self._google_app()
        data = {'grant_type': 'authorization_code', 'code': code, 'client_id': app['client_id'],
                'redirect_uri': app['redirect_uri']}
        if app['client_secret']:
            data['client_secret'] = app['client_secret']
        response = requests.post(app['token_url'], data=data, timeout=60)
        if response.status_code != 200 or not response.json().get('refresh_token'):
            raise UserError(self.env._("Google did not give access: %s", response.text[:300]))
        with self.env.cr.savepoint():
            self._set_secret('gdrive_refresh_token', response.json()['refresh_token'])
            self._om_backup_system_write({'gdrive_folder_id': False, 'gdrive_account': False})
        backend = self._backend()
        session = backend._session()
        about = session.get('https://www.googleapis.com/drive/v3/about', params={'fields': 'user(emailAddress)'},
                            timeout=60)
        email = about.json().get('user', {}).get('emailAddress') if about.status_code == 200 else False
        backend._folder_id(session)
        self._om_backup_system_write({'gdrive_account': email or False})

    def action_google_connect(self):
        self.ensure_one()
        check_not_neutralized(self.env)
        return self.env['om.backup.access.wizard']._action('google_connect', destination_id=self.id)

    # --- Dropbox and OneDrive connect ----------------------------------------------------------

    @api.model
    def _odoomates_app(self, provider, key):
        return (self.env['ir.config_parameter'].sudo().get_param('om_database_backup.%s_%s' % (provider, key))
                or ODOOMATES_CLOUD_APPS[provider][key])

    def _cloud_app(self):
        """Client id, secret, token address and redirect address for the sign-in."""
        self.ensure_one()
        provider = CLOUD_PROVIDERS.get(self.kind)
        if not provider:
            raise UserError(self.env._("This destination does not connect with a sign-in."))
        values = {'tenant': self.onedrive_tenant or 'common'}
        scope = provider['scope']
        if isinstance(scope, dict):
            scope = scope[self.onedrive_access or 'app']
        if self.cloud_auth_mode == 'own':
            if not self.cloud_client_id:
                raise UserError(self.env._("Enter the app key (client ID) and secret of your %s app.",
                                           provider['name']))
            return {'client_id': self.cloud_client_id, 'client_secret': self._get_secret('cloud_client_secret'),
                    'token_url': provider['token_url'] % values, 'redirect_uri': self.cloud_redirect_uri,
                    'auth_url': provider['auth_url'] % values, 'scope': scope}
        client_id = self._odoomates_app(self.kind, 'client_id')
        redirect = self._odoomates_app(self.kind, 'redirect_url')
        token_url = self._odoomates_app(self.kind, 'token_url')
        if not (client_id and redirect and token_url):
            raise UserError(self.env._(
                "The one-button %s connection is not available yet. Choose \"My own app\" and enter the key and "
                "secret of your own app.", provider['name']))
        return {'client_id': client_id, 'client_secret': '', 'token_url': token_url, 'redirect_uri': redirect,
                'auth_url': provider['auth_url'] % values, 'scope': scope}

    def _cloud_authorize_url(self):
        """Start the sign-in. The state is signed by the server and tied to this destination,
        this user and a one-time nonce stored as a hash."""
        self.ensure_one()
        provider = CLOUD_PROVIDERS.get(self.kind)
        if not provider:
            raise UserError(self.env._("This destination does not connect with a sign-in."))
        app = self._cloud_app()
        nonce = pysecrets.token_urlsafe(24)
        expiry = time.time() + 900
        self._om_backup_system_write({
            'oauth_state_hash': hashlib.sha256(nonce.encode()).hexdigest(), 'oauth_state_expiry': expiry})
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        state = sign_token('oauth', {
            'd': self.id, 'k': self.kind, 'u': self.env.uid, 'db': self.env.cr.dbname, 'n': nonce,
            'exp': int(expiry), 'r': base_url.rstrip('/') + provider['callback'],
        })
        params = {'client_id': app['client_id'], 'redirect_uri': app['redirect_uri'], 'response_type': 'code',
                  'scope': app['scope'], 'state': state}
        params.update(provider['extra'])
        return app['auth_url'] + '?' + urlencode(params)

    def _cloud_check_state(self, payload):
        """One-time check of the nonce of a signed state (signature already verified)."""
        self.ensure_one()
        record = self.sudo()
        stored = record.oauth_state_hash
        ok = bool(stored) and payload.get('k') == self.kind and record.oauth_state_expiry >= time.time() and (
            hashlib.sha256((payload.get('n') or '').encode()).hexdigest() == stored)
        self._om_backup_system_write({'oauth_state_hash': False, 'oauth_state_expiry': 0})
        return ok

    def _cloud_finish(self, code):
        import requests
        self.ensure_one()
        check_not_neutralized(self.env)
        app = self._cloud_app()
        data = {'grant_type': 'authorization_code', 'code': code, 'client_id': app['client_id'],
                'redirect_uri': app['redirect_uri']}
        if app['client_secret']:
            data['client_secret'] = app['client_secret']
        if self.kind == 'onedrive':
            data['scope'] = app['scope']
        response = requests.post(app['token_url'], data=data, timeout=60)
        if response.status_code != 200 or not response.json().get('refresh_token'):
            raise UserError(self.env._("The sign-in did not give access: %s", response.text[:300]))
        with self.env.cr.savepoint():
            self._set_secret('cloud_refresh_token', response.json()['refresh_token'])
            self._om_backup_system_write({'cloud_account': False})
        backend = self._backend()
        account = backend.account(backend._session())
        self._om_backup_system_write({'cloud_account': account or False})

    def action_cloud_connect(self):
        self.ensure_one()
        check_not_neutralized(self.env)
        return self.env['om.backup.access.wizard']._action('cloud_connect', destination_id=self.id)

    def action_clear_host_key(self):
        self.ensure_one()
        return self.env['om.backup.access.wizard']._action('clear_host_key', destination_id=self.id)
