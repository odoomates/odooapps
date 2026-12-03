import re

from markupsafe import Markup
from requests import RequestException

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.om_shopify_store import ACCESS_SCOPES_QUERY, SHOP_QUERY
from ..tools.client import (
    DEFAULT_SCOPES,
    ShopifyAuthError,
    ShopifyClient,
    ShopifyError,
    ShopifyUserError,
    is_valid_shop_domain,
    normalize_shop_domain,
)

# the address bar of the Shopify admin: admin.shopify.com/store/<handle>/...
ADMIN_URL_RE = re.compile(r'admin\.shopify\.com/store/([a-z0-9][a-z0-9-]*)')
# the pages of Shopify the assistant opens, for the store once its address is known
SHOPIFY_PAGES = {
    'admin': 'https://admin.shopify.com/store/{handle}',
    'domains': 'https://admin.shopify.com/store/{handle}/settings/domains',
    'app_development': 'https://admin.shopify.com/store/{handle}/settings/apps/development',
    'dev_dashboard': 'https://dev.shopify.com/',
}
STEPS = ['method', 'store', 'app', 'credentials', 'settings', 'imports']


class OmShopifySetupWizard(models.TransientModel):
    """ Connect a store, one task a page: choose how, the store address, the
    app in Shopify, its credentials (checked at once), the Odoo settings, the
    first imports. """
    _name = 'om.shopify.setup.wizard'
    _description = 'Connect a Shopify Store'

    step = fields.Selection([
        ('method', 'Method'),
        ('store', 'Store'),
        ('app', 'App'),
        ('credentials', 'Credentials'),
        ('settings', 'Settings'),
        ('imports', 'First Imports'),
    ], default='method', required=True)
    store_id = fields.Many2one('om.shopify.store')
    sync_ids = fields.One2many(related='store_id.connector_sync_ids', readonly=False, string='Sync Schedule')
    shop_domain = fields.Char(string='Store Address', help="my-store.myshopify.com")
    auth_type = fields.Selection([
        ('token', 'Admin API Access Token (custom app)'),
        ('client_credentials', 'Client ID and Secret (Dev Dashboard app)'),
        ('oauth', 'Install by Link (OAuth)'),
    ], string='Authentication', default='client_credentials', required=True)
    client_id = fields.Char(string='Client ID')
    client_secret = fields.Char(string='Client Secret')
    access_token = fields.Char(string='Access Token')
    webhook_base_url = fields.Char(string='Odoo Public URL', help="https address of this Odoo, for the webhooks.")
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    warehouse_id = fields.Many2one('stock.warehouse', domain="[('company_id', '=', company_id)]")
    journal_id = fields.Many2one('account.journal', string='Payment Journal',
                                 domain="[('type', 'in', ('bank', 'cash', 'credit')), ('company_id', '=', company_id)]",
                                 help="Journal of the payments of the paid orders. Empty: orders are invoiced, not paid.")
    tax_mode = fields.Selection([('shopify', 'Taxes of Shopify'), ('odoo', 'Taxes of Odoo')], default='shopify',
                                required=True)
    import_products = fields.Boolean(string='Import All Products', default=True)
    bulk_import = fields.Boolean(
        string='Bulk Import', default=True,
        help="Asks Shopify for the whole catalogue in one file: much faster for large catalogues. Needs bulk queries "
             "enabled on the app. Unticked: page after page.")
    order_import_from = fields.Datetime(string='Import Orders From', default=lambda self: fields.Datetime.now())
    export_stock = fields.Boolean(string='Send the Stock', default=True)
    shop_name = fields.Char(related='store_id.shop_name')

    # guidance: the progress, the links to Shopify, the scopes to copy, what Shopify says of each value
    progress = fields.Html(compute='_compute_progress', sanitize=False)
    shop_handle = fields.Char(compute='_compute_links')
    link_admin = fields.Char(compute='_compute_links')
    link_domains = fields.Char(compute='_compute_links')
    link_app_development = fields.Char(compute='_compute_links')
    link_dev_dashboard = fields.Char(compute='_compute_links')
    oauth_redirect_url = fields.Char(string='Allowed Redirection URL', compute='_compute_oauth_urls')
    oauth_app_url = fields.Char(string='App URL', compute='_compute_oauth_urls')
    base_url = fields.Char(compute='_compute_oauth_urls')
    base_url_public = fields.Boolean(compute='_compute_oauth_urls')
    scopes_comma = fields.Char(string='Scopes, separated by commas', compute='_compute_scopes')
    scopes_lines = fields.Text(string='Scopes, one per line', compute='_compute_scopes')
    scopes_html = fields.Html(compute='_compute_scopes', sanitize=False)
    domain_check = fields.Html(readonly=True, sanitize=False)
    connection_check = fields.Html(readonly=True, sanitize=False)

    @api.depends('step')
    def _compute_progress(self):
        labels = dict(self._fields['step']._description_selection(self.env))
        for wizard in self:
            current = STEPS.index(wizard.step) if wizard.step in STEPS else 0
            items = []
            for index, step in enumerate(STEPS):
                state = 'done' if index < current else 'current' if index == current else 'todo'
                items.append(Markup(
                    '<li class="o_om_shopify_stepper_%s"><span class="o_om_shopify_stepper_dot">%s</span>'
                    '<span class="o_om_shopify_stepper_label">%s</span></li>') % (
                    state, '✓' if state == 'done' else index + 1, labels[step]))
            wizard.progress = Markup('<ol class="o_om_shopify_stepper">%s</ol>') % Markup().join(items)

    @api.depends('shop_domain')
    def _compute_links(self):
        for wizard in self:
            domain = wizard._shop_domain()
            handle = domain.split('.')[0] if is_valid_shop_domain(domain) else ''
            wizard.shop_handle = handle
            for page, url in SHOPIFY_PAGES.items():
                if '{handle}' in url:
                    url = url.format(handle=handle) if handle else 'https://admin.shopify.com/'
                wizard[f'link_{page}'] = url

    @api.depends('webhook_base_url')
    def _compute_oauth_urls(self):
        """ The same addresses as the store will have (its fields of the same
        names), and whether Shopify can reach this Odoo. """
        base_url = self.get_base_url()
        public = base_url.startswith('https://') and not re.search(r'//(localhost|127\.|0\.0\.0\.0|\[::1\])', base_url)
        for wizard in self:
            root = (wizard.webhook_base_url or base_url).rstrip('/')
            wizard.oauth_redirect_url = f'{root}/om_shopify/oauth/callback'
            wizard.oauth_app_url = f'{root}/om_shopify/oauth/install'
            wizard.base_url = base_url
            wizard.base_url_public = public

    def _compute_scopes(self):
        scopes = self._required_scopes()
        chips = Markup('').join(Markup('<code class="o_om_shopify_scope">%s</code>') % scope for scope in scopes)
        for wizard in self:
            wizard.scopes_comma = ','.join(scopes)
            wizard.scopes_lines = '\n'.join(scopes)
            wizard.scopes_html = Markup('<div class="o_om_shopify_scopes">%s</div>') % chips

    @staticmethod
    def _required_scopes():
        return [scope for scope in DEFAULT_SCOPES.split(',') if scope]

    def _shop_domain(self):
        """ The myshopify.com address, also from an address of the admin
        (admin.shopify.com/store/my-store) pasted as is. """
        value = (self.shop_domain or '').strip().lower()
        admin = ADMIN_URL_RE.search(value)
        if admin:
            return f'{admin.group(1)}.myshopify.com'
        return normalize_shop_domain(value)

    @staticmethod
    def _check_html(state, message):
        css, mark = {'ok': ('text-success', '✓'), 'warn': ('text-warning', '!'), 'fail': ('text-danger', '✗')}[state]
        return Markup('<div class="%s mb-1"><b>%s</b> %s</div>') % (css, mark, message)

    # ------------------------------------------------------------
    # LIVE CHECKS
    # ------------------------------------------------------------

    @api.onchange('shop_domain')
    def _onchange_shop_domain(self):
        if not (self.shop_domain or '').strip():
            self.domain_check = False
            return
        domain = self._shop_domain()
        if is_valid_shop_domain(domain):
            if domain != self.shop_domain:
                self.shop_domain = domain
            self.domain_check = self._check_html('ok', self.env._("Store address %(domain)s.", domain=domain))
        else:
            self.domain_check = self._check_html('fail', self.env._(
                "%(value)s is not the Shopify address of a store: it ends in .myshopify.com (e.g. my-store.myshopify.com), "
                "even when your shop has its own domain. Your Shopify admin shows it in Settings › Domains.",
                value=self.shop_domain))

    @api.onchange('shop_domain', 'auth_type', 'access_token', 'client_id', 'client_secret')
    def _onchange_credentials(self):
        self.connection_check = self._connection_check()

    def _connection_check(self):
        """ What Shopify says of the credentials, before anything is saved:
        the store they open, and the scopes the app is missing. False when
        there is nothing to check yet. """
        self.ensure_one()
        domain = self._shop_domain()
        if not is_valid_shop_domain(domain) or self.auth_type == 'oauth':
            return False
        token = (self.access_token or '').strip()
        client_id, client_secret = (self.client_id or '').strip(), (self.client_secret or '').strip()
        if self.auth_type == 'token' and not token:
            return False
        if self.auth_type == 'client_credentials' and not (client_id and client_secret):
            return False
        try:
            if self.auth_type == 'client_credentials':
                token, _seconds = ShopifyClient.fetch_client_credentials_token(domain, client_id, client_secret)
            client = ShopifyClient(domain, token)
            shop = client.execute(SHOP_QUERY).get('shop') or {}
        except ShopifyAuthError:
            if self._store_missing(domain):
                return self._check_html('fail', self._missing_store_message(domain))
            return self._check_html('fail', self._refused_message(domain, token))
        except ShopifyUserError as error:
            if str(error).startswith('No store'):
                return self._check_html('fail', self._missing_store_message(domain))
            return self._check_html('fail', self.env._("Shopify says: %(error)s", error=error))
        except (ShopifyError, RequestException):
            return self._check_html('fail', self.env._(
                "Shopify cannot be reached right now: check the internet connection of this Odoo, then try again."))
        checks = [self._check_html('ok', self.env._(
            "Connected to %(shop)s (%(domain)s).", shop=shop.get('name') or domain,
            domain=shop.get('myshopifyDomain') or domain))]
        try:
            installation = client.execute(ACCESS_SCOPES_QUERY).get('currentAppInstallation') or {}
            granted = {scope.get('handle') for scope in installation.get('accessScopes') or []}
        except (UserError, ShopifyError, RequestException):
            granted = None
        checks.append(self._scopes_check(granted))
        return Markup('').join(checks)

    @staticmethod
    def _store_missing(domain):
        """ Whether Shopify has no store at this address: a store refuses a
        call without token, an unknown address answers 404. """
        try:
            ShopifyClient(domain, '').execute(SHOP_QUERY)
        except ShopifyUserError as error:
            return str(error).startswith('No store')
        except (UserError, ShopifyError, RequestException):
            return False
        return False

    def _missing_store_message(self, domain):
        return self.env._("Shopify finds no store at %(domain)s: check the address. Your Shopify admin shows it in "
                          "Settings › Domains (the one ending in .myshopify.com).", domain=domain)

    def _refused_message(self, domain, token):
        if self.auth_type == 'client_credentials':
            return self.env._(
                "Shopify refuses this Client ID and Client Secret for %(domain)s. Copy both again from the Settings of "
                "the app in the Dev Dashboard, and check that the app is installed on this store. The store must belong "
                "to the same organization as the app: for the store of another organization, choose Install by Link.",
                domain=domain)
        if not token.startswith('shpat_'):
            return self.env._(
                "This is not an Admin API access token: that one starts with shpat_. The API key and the API secret "
                "key of the app are something else: copy the Admin API access token (Reveal token once).")
        return self.env._(
            "Shopify refuses this token for %(domain)s. Check that it is the token of the app installed on this store "
            "(not on another store), copied whole. If the app was uninstalled, its token stopped working: install "
            "the app again and copy its new token.", domain=domain)

    def _scopes_check(self, granted):
        """ The scopes of DEFAULT_SCOPES the app was not given. A write scope
        includes the read scope of the same resource. """
        required = self._required_scopes()
        if granted is None:
            return self._check_html('warn', self.env._(
                "Shopify did not tell which scopes the app has: check that all the scopes of the list are ticked."))
        missing = [scope for scope in required
                   if scope not in granted and not (scope.startswith('read_') and f'write_{scope[5:]}' in granted)]
        if not missing:
            return self._check_html('ok', self.env._("All the %(count)s scopes Odoo needs are granted.",
                                                     count=len(required)))
        if self.auth_type == 'token':
            todo = self.env._("In the app, open Configure Admin API scopes, tick them, Save, then install the app "
                              "again (or update it) when Shopify asks.")
        else:
            todo = self.env._("In the Dev Dashboard, add them to the Scopes of a new version of the app, Release it, "
                              "then update the app on the store when Shopify asks.")
        return self._check_html('fail', Markup('%s <b>%s</b>. %s %s') % (
            self.env._("The app is missing these scopes:"), ', '.join(missing), todo,
            self.env._("Then paste the value here again: Odoo checks once more.")))

    # ------------------------------------------------------------
    # ONE TASK A PAGE
    # ------------------------------------------------------------

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new', 'name': _("Connect a Shopify Store"),
                'context': {'dialog_size': 'extra-large'}}

    def _go(self, step):
        self.step = step
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        return self._go(STEPS[max(STEPS.index(self.step) - 1, 0)])

    def action_method_chosen(self):
        return self._go('store')

    def action_store_given(self):
        self.ensure_one()
        domain = self._shop_domain()
        if not is_valid_shop_domain(domain):
            raise UserError(_("%(domain)s is not a store address: it looks like my-store.myshopify.com.",
                              domain=domain or '""'))
        self.shop_domain = domain
        return self._go('app')

    def action_app_ready(self):
        return self._go('credentials')

    def action_connect(self):
        self.ensure_one()
        domain = normalize_shop_domain(self.shop_domain)
        if not is_valid_shop_domain(domain):
            raise UserError(_("%(domain)s is not a store address: it looks like my-store.myshopify.com.", domain=domain))
        vals = {
            'name': domain.split('.')[0].replace('-', ' ').title(),
            'shop_domain': domain,
            'auth_type': self.auth_type,
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'access_token': self.access_token if self.auth_type == 'token' else False,
            'webhook_base_url': self.webhook_base_url,
            'company_id': self.company_id.id,
        }
        store = self.store_id
        if store:
            store.write(vals)
        else:
            store = self.env['om.shopify.store'].create(vals)
            self.store_id = store
        if self.auth_type == 'oauth':
            # Shopify asks the merchant, then comes back to the store
            return store.action_shopify_oauth_start()
        store.action_shopify_connect()
        if store.state != 'connected':
            raise UserError(store.last_error or _("Shopify refused the connection."))
        self.write({'step': 'settings', 'warehouse_id': store.warehouse_id.id,
                    'journal_id': store.workflow_id.journal_id.id, 'webhook_base_url': store.webhook_base_url})
        return self._reopen()

    def action_settings(self):
        self.ensure_one()
        store = self.store_id
        store.write({'warehouse_id': self.warehouse_id.id or store.warehouse_id.id, 'tax_mode': self.tax_mode})
        store.workflow_id.write({'journal_id': self.journal_id.id, 'register_payment': bool(self.journal_id)})
        self.step = 'imports'
        return self._reopen()

    def action_finish(self):
        self.ensure_one()
        store = self.store_id
        store.order_import_from = self.order_import_from
        store.stock_export = self.export_stock
        store.product_bulk_import = self.bulk_import
        if self.import_products:
            store.action_shopify_import_products()
        store.action_shopify_import_orders()
        return {'type': 'ir.actions.act_window', 'res_model': 'om.shopify.store', 'res_id': store.id,
                'view_mode': 'form', 'target': 'current'}
