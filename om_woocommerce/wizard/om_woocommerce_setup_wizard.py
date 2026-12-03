import re

from markupsafe import Markup
from requests import RequestException

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools import WooAuthError, WooClient, WooError, WooUserError, normalize_site_url

# the steps of each way to connect: a key pasted, or Odoo approved in WordPress
STEPS = {
    'keys': ['store', 'method', 'key', 'credentials', 'webhooks', 'settings', 'imports'],
    'authorize': ['store', 'method', 'webhooks', 'settings', 'imports'],
}
LOCAL_URL_RE = re.compile(r'//(localhost|127\.|0\.0\.0\.0|\[::1\]|10\.|192\.168\.)')


def _no_wait(_seconds):
    """ A live check answers at once: no wait between the tries of a call. """


class OmWoocommerceSetupWizard(models.TransientModel):
    """ Connect a store, one task a page: the site (checked at once), how to connect, the REST API
    key made in WooCommerce and pasted (checked at once), the webhooks, the Odoo settings, the
    first imports. With the approval in WordPress, Odoo connects at the end, when WordPress sends
    the administrator back to Odoo. """
    _name = 'om.woocommerce.setup.wizard'
    _description = 'Connect a WooCommerce Store'

    step = fields.Selection([
        ('store', 'Site'),
        ('method', 'Method'),
        ('key', 'API Key'),
        ('credentials', 'Credentials'),
        ('webhooks', 'Webhooks'),
        ('settings', 'Settings'),
        ('imports', 'First Imports'),
    ], default='store', required=True)
    store_id = fields.Many2one('om.woocommerce.store')
    sync_ids = fields.One2many(related='store_id.connector_sync_ids', readonly=False, string='Sync Schedule')
    site_url = fields.Char(string='Site Address', help="https://shop.example.com")
    auth_method = fields.Selection([
        ('keys', 'Paste a REST API Key'),
        ('authorize', 'Approve Odoo in WordPress'),
    ], string='Connect By', default='keys', required=True,
        help="Paste a REST API Key: made in WooCommerce > Settings > Advanced > REST API.\nApprove Odoo in "
             "WordPress: you log in to WordPress and approve Odoo, which gets its key itself. Odoo must be reachable "
             "at an https address.")
    keys_url = fields.Char(string='Make a Key', compute='_compute_keys_url')
    consumer_key = fields.Char(help="WooCommerce > Settings > Advanced > REST API > Add key, with Read/Write "
                                    "permission.")
    consumer_secret = fields.Char()
    webhook_base_url = fields.Char(string='Odoo Public URL', default=lambda self: self._default_public_url(),
                                   help="The https address of this Odoo, reachable from the site: for the webhooks "
                                        "and the approval in WordPress.")
    public_url_ok = fields.Boolean(compute='_compute_public_url_ok')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    # found by the live checks, then set on the store
    rest_route = fields.Boolean(help="The site has no pretty permalinks: the API is reached through ?rest_route=.")
    query_auth = fields.Boolean(help="The server drops the Authorization header: the key goes in the address.")

    # Settings
    warehouse_id = fields.Many2one('stock.warehouse', domain="[('company_id', '=', company_id)]",
                                   default=lambda self: self.env['stock.warehouse'].search(
                                       [('company_id', '=', self.env.company.id)], limit=1))
    journal_id = fields.Many2one('account.journal', string='Payment Journal',
                                 domain="[('type', 'in', ('bank', 'cash', 'credit')), ('company_id', '=', company_id)]",
                                 default=lambda self: self.env['account.journal'].search(
                                     [('type', '=', 'bank'), ('company_id', '=', self.env.company.id)], limit=1),
                                 help="Journal of the payments of the paid orders. Empty: orders are invoiced, "
                                      "not paid.")
    tax_mode = fields.Selection([('woocommerce', 'Taxes of WooCommerce'), ('odoo', 'Taxes of Odoo')],
                                default='woocommerce', required=True)
    order_status_ids = fields.Many2many(
        'om.woocommerce.order.status', string='Statuses to Import',
        default=lambda self: self.env['om.woocommerce.order.status'].search(
            [('code', 'in', ('processing', 'completed', 'on-hold'))]))
    product_match = fields.Selection([
        ('sku', 'SKU'),
        ('barcode', 'GTIN, UPC, EAN or ISBN'),
        ('sku_barcode', 'SKU, then GTIN'),
    ], string='Match Products On', default='sku_barcode', required=True)
    product_auto_create = fields.Boolean(string='Create Missing Products', default=True)

    # First imports
    import_products = fields.Boolean(string='Import All Products', default=True)
    import_customers = fields.Boolean(string='Import the Customers')
    import_orders = fields.Boolean(string='Import Orders', default=True)
    order_import_from = fields.Datetime(string='Import Orders From', default=lambda self: fields.Datetime.now())
    export_stock = fields.Boolean(string='Send the Stock', default=True,
                                  help="Every 15 minutes, for the linked products.")
    wp_username = fields.Char(string='WordPress User')
    wp_app_password = fields.Char(string='Application Password',
                                  help="Users > Profile > Application Passwords in WordPress: for the images of the "
                                       "products exported from Odoo. Optional.")
    site_name = fields.Char(related='store_id.site_name')

    # guidance: the progress, the links to WordPress, what WooCommerce says of each value
    progress = fields.Html(compute='_compute_progress', sanitize=False)
    link_admin = fields.Char(compute='_compute_links')
    link_permalinks = fields.Char(compute='_compute_links')
    link_webhooks = fields.Char(compute='_compute_links')
    base_url = fields.Char(compute='_compute_base_url')
    base_url_public = fields.Boolean(compute='_compute_base_url')
    site_check = fields.Html(readonly=True, sanitize=False)
    connection_check = fields.Html(readonly=True, sanitize=False)
    webhook_count = fields.Integer(related='store_id.webhook_count')

    @api.model
    def _default_public_url(self):
        url = self.get_base_url() or ''
        return url if url.startswith('https://') else False

    def _steps(self):
        self.ensure_one()
        return STEPS[self.auth_method or 'keys']

    @api.depends('step', 'auth_method')
    def _compute_progress(self):
        labels = dict(self._fields['step']._description_selection(self.env))
        for wizard in self:
            steps = wizard._steps()
            current = steps.index(wizard.step) if wizard.step in steps else 0
            items = []
            for index, step in enumerate(steps):
                state = 'done' if index < current else 'current' if index == current else 'todo'
                items.append(Markup(
                    '<li class="o_om_woocommerce_stepper_%s"><span class="o_om_woocommerce_stepper_dot">%s</span>'
                    '<span class="o_om_woocommerce_stepper_label">%s</span></li>') % (
                    state, '✓' if state == 'done' else index + 1, labels[step]))
            wizard.progress = Markup('<ol class="o_om_woocommerce_stepper">%s</ol>') % Markup().join(items)

    @api.depends('site_url')
    def _compute_keys_url(self):
        for wizard in self:
            url = normalize_site_url(wizard.site_url) if wizard.site_url else ''
            wizard.keys_url = f'{url}/wp-admin/admin.php?page=wc-settings&tab=advanced&section=keys&create-key=1' \
                if url else False

    @api.depends('site_url')
    def _compute_links(self):
        for wizard in self:
            url = normalize_site_url(wizard.site_url) if wizard.site_url else ''
            wizard.link_admin = f'{url}/wp-admin/' if url else False
            wizard.link_permalinks = f'{url}/wp-admin/options-permalink.php' if url else False
            wizard.link_webhooks = f'{url}/wp-admin/admin.php?page=wc-settings&tab=advanced&section=webhooks' \
                if url else False

    @api.depends('webhook_base_url')
    def _compute_public_url_ok(self):
        for wizard in self:
            wizard.public_url_ok = bool(wizard.webhook_base_url and wizard.webhook_base_url.startswith('https://'))

    def _compute_base_url(self):
        base_url = self.get_base_url()
        public = base_url.startswith('https://') and not LOCAL_URL_RE.search(base_url)
        for wizard in self:
            wizard.base_url = base_url
            wizard.base_url_public = public

    @staticmethod
    def _check_html(state, message):
        css, mark = {'ok': ('text-success', '✓'), 'warn': ('text-warning', '!'), 'fail': ('text-danger', '✗')}[state]
        return Markup('<div class="%s mb-1"><b>%s</b> %s</div>') % (css, mark, message)

    # ------------------------------------------------------------
    # LIVE CHECKS
    # ------------------------------------------------------------

    def _woo_check_site(self, url):
        """ ``(state, message, rest_route)``: whether ``url`` is a WordPress site with the REST API
        of WooCommerce, reached with pretty permalinks or through ``?rest_route=``. No key needed,
        nothing written. """
        if not url.startswith('https://'):
            return 'fail', self.env._(
                "%(url)s is not an https address: WooCommerce accepts a REST API key over https only. Give the "
                "https address of the site (the site needs an SSL certificate).", url=url), False
        wordpress = False
        for rest_route in (False, True):
            client = WooClient(url, '', '', rest_route=rest_route, sleep=_no_wait, timeout=20)
            try:
                index = client.get('', namespace='', auth=False)
            except WooUserError:
                continue
            except (WooError, WooAuthError, UserError, RequestException):
                return 'fail', self.env._(
                    "%(url)s cannot be reached right now: check the address, and that the site is online.",
                    url=url), False
            if not isinstance(index, dict) or index.get('namespaces') is None:
                continue
            wordpress = True
            if 'wc/v3' in index['namespaces']:
                name = index.get('name') or url
                if rest_route:
                    return 'warn', self.env._(
                        "WooCommerce found on %(name)s, but the permalinks of the site are Plain: Odoo reaches the "
                        "REST API through ?rest_route=, which works. For the usual address (/wp-json/), choose "
                        "another permalink structure in Settings › Permalinks of WordPress, such as Post name.",
                        name=name), True
                return 'ok', self.env._("WooCommerce found on %(name)s.", name=name), False
            break
        if wordpress:
            return 'fail', self.env._(
                "%(url)s is a WordPress site, but its REST API has no WooCommerce (wc/v3): activate the WooCommerce "
                "plugin (version 3.5 or newer) in Plugins of WordPress.", url=url), False
        return 'fail', self.env._(
            "No WordPress REST API at %(url)s: check the address (the address of the shop, not of a page), and that "
            "a security plugin does not block the REST API (/wp-json/).", url=url), False

    @api.onchange('site_url')
    def _onchange_site_url(self):
        if not (self.site_url or '').strip():
            self.site_check = False
            return
        url = normalize_site_url(self.site_url)
        if url != self.site_url:
            self.site_url = url
        state, message, rest_route = self._woo_check_site(url)
        self.rest_route = rest_route
        self.site_check = self._check_html(state, message)

    @api.onchange('consumer_key', 'consumer_secret')
    def _onchange_credentials(self):
        url = normalize_site_url(self.site_url or '')
        key, secret = (self.consumer_key or '').strip(), (self.consumer_secret or '').strip()
        if not (url.startswith('https://') and key and secret):
            self.connection_check = False
            return
        _success, html, query_auth = self._woo_check_key(url, key, secret, rest_route=self.rest_route)
        self.query_auth = query_auth
        self.connection_check = html

    def _woo_check_key(self, url, key, secret, rest_route=False, query_auth=None):
        """ ``(success, html, query_auth)``: what WooCommerce says of the key: accepted (a read of
        the settings), with the write permission (an empty batch, which changes nothing), and the
        versions of WooCommerce and WordPress when the site gives them. ``query_auth`` None: tried
        in the Authorization header, then in the address. Nothing written. """
        checks = []
        if not key.startswith('ck_') or not secret.startswith('cs_'):
            checks.append(self._check_html('warn', self.env._(
                "A consumer key starts with ck_ and a consumer secret with cs_: check that both were copied whole, "
                "each in its field.")))
        modes = [query_auth] if query_auth is not None else [False, True]
        client = error = None
        for mode in modes:
            client = WooClient(url, key, secret, query_auth=mode, rest_route=rest_route, sleep=_no_wait, timeout=30)
            try:
                client.get('settings/general/woocommerce_currency')
            except WooAuthError as e:
                error = e
                continue
            except (WooError, RequestException):
                checks.append(self._check_html('fail', self.env._(
                    "%(url)s cannot be reached right now: check the address, and that the site is online.",
                    url=url)))
                return False, Markup('').join(checks), False
            except UserError as e:
                checks.append(self._check_html('fail', self.env._(
                    "WooCommerce did not answer as expected: %(error)s", error=e)))
                return False, Markup('').join(checks), False
            error = None
            break
        if error:
            checks.append(self._check_html('fail', self._woo_refused_message(str(error))))
            return False, Markup('').join(checks), False
        query_auth = client.query_auth
        checks.append(self._check_html('ok', self.env._("Key accepted, with the read permission.")))
        if query_auth:
            checks.append(self._check_html('warn', self.env._(
                "The server of the site drops the Authorization header: Odoo sends the key in the address of each "
                "call instead (Credentials in the Address, on the store), which works over https.")))
        try:
            client.post('products/batch', {})
            checks.append(self._check_html('ok', self.env._("The key has the write permission.")))
            success = True
        except WooAuthError as e:
            checks.append(self._check_html('fail', self.env._(
                "The key has no write permission (WooCommerce says: %(error)s). Odoo writes the stock, prices, "
                "statuses and webhooks: in WooCommerce › Settings › Advanced › REST API, make a new key with the "
                "permission Read/Write, then paste it here.", error=e)))
            success = False
        except (WooError, WooUserError, UserError, RequestException):
            checks.append(self._check_html('warn', self.env._(
                "Odoo could not check the write permission: make sure the key has the permission Read/Write.")))
            success = True
        try:
            status = client.get('system_status', {'_fields': 'environment.version,environment.wp_version'}) or {}
        except (WooError, WooAuthError, WooUserError, UserError, RequestException):
            status = {}
        environment = status.get('environment') if isinstance(status, dict) else None
        if isinstance(environment, dict) and environment.get('version'):
            checks.append(self._check_html('ok', self.env._(
                "WooCommerce %(woo)s on WordPress %(wp)s.", woo=environment['version'],
                wp=environment.get('wp_version') or '?')))
        return success, Markup('').join(checks), query_auth

    def _woo_refused_message(self, error):
        words = error.lower()
        if 'read permission' in words:
            return self.env._(
                "This key has no read permission (it is Write only). Make a new key with the permission Read/Write, "
                "then paste it here.")
        if 'secret is invalid' in words:
            return self.env._(
                "WooCommerce knows this consumer key but refuses the consumer secret: copy the consumer secret again "
                "from the page of the new key. WooCommerce shows it only once; if it was lost, revoke the key and "
                "make a new one.")
        if 'cannot' in words or 'not allowed' in words:
            return self.env._(
                "WooCommerce did not let this key read the settings of the shop (it says: %(error)s). Either the "
                "consumer key is not right (copy it again, whole), or the user of the key may not manage the shop: "
                "make the key for a user with the role Administrator or Shop Manager, then paste it here.",
                error=error)
        return self.env._(
            "WooCommerce refuses this consumer key and secret (it says: %(error)s). Copy both again from the page "
            "of the new key: WooCommerce shows them only once; if they were lost, revoke the key and make a "
            "new one.", error=error)

    # ------------------------------------------------------------
    # ONE TASK A PAGE
    # ------------------------------------------------------------

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new', 'name': _("Connect a WooCommerce Store"),
                'context': {'dialog_size': 'extra-large'}}

    def _go(self, step):
        self.step = step
        return self._reopen()

    def _save_store(self, vals):
        self.ensure_one()
        url = normalize_site_url(self.site_url)
        if not url.startswith('https://'):
            raise UserError(_("WooCommerce accepts a key over https only: %(url)s is not an https address.", url=url))
        vals = {'site_url': url, 'webhook_base_url': self.webhook_base_url, 'company_id': self.company_id.id, **vals}
        store = self.store_id
        if store:
            store.write(vals)
        else:
            host = url.split('://', 1)[-1].split('/')[0].removeprefix('www.')
            store = self.env['om.woocommerce.store'].create({'name': host.split('.')[0].replace('-', ' ').title(),
                                                              **vals})
            self.store_id = store
        return store

    def action_back(self):
        self.ensure_one()
        steps = self._steps()
        index = steps.index(self.step) if self.step in steps else 0
        return self._go(steps[max(index - 1, 0)])

    def action_store_given(self):
        self.ensure_one()
        url = normalize_site_url(self.site_url)
        if not url.startswith('https://'):
            raise UserError(_("WooCommerce accepts a key over https only: %(url)s is not an https address.",
                              url=url or '""'))
        self.site_url = url
        return self._go('method')

    def action_method_chosen(self):
        self.ensure_one()
        return self._go('key' if self.auth_method == 'keys' else 'webhooks')

    def action_key_ready(self):
        return self._go('credentials')

    def action_connect(self):
        """ With a key: connect now, then the webhooks. With the approval: the settings first, the
        approval at the end. """
        self.ensure_one()
        if self.auth_method == 'authorize':
            if not self.public_url_ok:
                raise UserError(_("Set the Odoo Public URL (an https address the site can reach), or paste a REST "
                                  "API key instead."))
            self._save_store({})
            self.step = 'settings'
            return self._reopen()
        if not self.consumer_key or not self.consumer_secret:
            raise UserError(_("Set the consumer key and secret."))
        vals = {'consumer_key': self.consumer_key, 'consumer_secret': self.consumer_secret}
        if self.query_auth:
            vals['query_auth'] = True
        store = self._save_store(vals)
        try:
            store.action_woo_connect()
        except RequestException as e:
            raise UserError(_("%(url)s cannot be reached right now: check the address, and that the site is "
                              "online.", url=store.site_url)) from e
        if store.state != 'connected':
            raise UserError(store.last_error or _("WooCommerce refused the connection."))
        if store.workflow_id.journal_id:
            self.journal_id = store.workflow_id.journal_id
        self.step = 'webhooks'
        return self._reopen()

    def action_webhooks(self):
        """ Webhooks step. With a key: the store is connected; a new Odoo Public URL subscribes the
        webhooks again. With the approval: save the store (the approval needs the public URL). """
        self.ensure_one()
        if self.auth_method == 'authorize':
            return self.action_connect()
        store = self.store_id
        if (self.webhook_base_url or False) != (store.webhook_base_url or False):
            store.webhook_base_url = self.webhook_base_url
            if store._woo_webhooks_possible():
                store.action_woo_sync_webhooks()
        self.step = 'settings'
        return self._reopen()

    def action_settings(self):
        self.ensure_one()
        store = self.store_id
        vals = {
            'warehouse_id': self.warehouse_id.id or store.warehouse_id.id,
            'tax_mode': self.tax_mode,
            'order_status_ids': [fields.Command.set(self.order_status_ids.ids)],
            'product_match': self.product_match,
            'product_auto_create': self.product_auto_create,
        }
        if store.site_name:
            vals['name'] = store.site_name
        store.write(vals)
        store.workflow_id.write({'journal_id': self.journal_id.id, 'register_payment': bool(self.journal_id)})
        self.step = 'imports'
        return self._reopen()

    def _pending(self):
        return ','.join(name for name, todo in (
            ('products', self.import_products), ('customers', self.import_customers),
            ('orders', self.import_orders), ('stock', self.export_stock)) if todo)

    def action_finish(self):
        self.ensure_one()
        store = self.store_id
        vals = {'order_import_from': self.order_import_from, 'stock_export': self.export_stock,
                'order_auto_import': self.import_orders}
        if self.wp_username and self.wp_app_password:
            vals.update(wp_username=self.wp_username, wp_app_password=self.wp_app_password)
        store.write(vals)
        store.sudo().setup_pending = self._pending()
        if store.state != 'connected':
            # approval in WordPress: the imports start when WordPress sends the administrator back
            return store.action_woo_authorize()
        store._woo_start_pending()
        return {'type': 'ir.actions.act_window', 'res_model': 'om.woocommerce.store', 'res_id': store.id,
                'view_mode': 'form', 'target': 'current'}
