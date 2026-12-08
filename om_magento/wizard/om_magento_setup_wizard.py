from markupsafe import Markup
from requests import RequestException

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools import MagentoAuthError, MagentoClient, MagentoError, MagentoUserError, normalize_base_url
from ..tools.client import search_params

STEPS = {
    'token': ['store', 'method', 'integration', 'credentials', 'settings', 'imports'],
    'admin': ['store', 'method', 'credentials', 'settings', 'imports'],
}
# the reads the live check makes, one per resource it can check without changing anything
PROBES = [
    ('Magento_Backend::store', 'store/storeConfigs', None),
    ('Magento_Sales::actions_view', 'orders', 'entity_id'),
    ('Magento_Sales::sales_invoice', 'invoices', 'entity_id'),
    ('Magento_Sales::sales_creditmemo', 'creditmemos', 'entity_id'),
    ('Magento_Catalog::catalog', 'products', 'sku'),
    ('Magento_Customer::customer', 'customers/search', 'id'),
    ('Magento_Catalog::attributes_attributes', 'products/attributes', 'attribute_code'),
    ('Magento_InventoryApi::source', 'inventory/sources', 'source_code'),
]


def _no_wait(_seconds):
    """ A live check answers at once: no wait between the tries of a call. """


class OmMagentoSetupWizard(models.TransientModel):
    """ Connect a store, one task a page: the store address (checked at once), how to connect, the
    integration made in Magento, its access token (checked at once, with the API resources Odoo
    uses), the Odoo settings, the first imports. """
    _name = 'om.magento.setup.wizard'
    _description = 'Connect a Magento Store'

    step = fields.Selection([
        ('store', 'Store'),
        ('method', 'Method'),
        ('integration', 'Integration'),
        ('credentials', 'Credentials'),
        ('settings', 'Settings'),
        ('imports', 'First Imports'),
    ], default='store', required=True)
    store_id = fields.Many2one('om.magento.store')
    sync_ids = fields.One2many(related='store_id.connector_sync_ids', readonly=False, string='Sync Schedule')
    base_url = fields.Char(string='Store Address', help="https://shop.example.com")
    store_code = fields.Char(string='Store Code', default='all')
    auth_method = fields.Selection([
        ('token', 'Integration Access Token'),
        ('admin', 'Admin User'),
    ], string='Connect With', default='token', required=True)
    access_token = fields.Char()
    admin_username = fields.Char(string='Admin User')
    admin_password = fields.Char()
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)

    # Settings
    website_id = fields.Many2one('om.magento.website', string='Website', domain="[('store_id', '=', store_id)]",
                                 help="Only the orders, products and customers of this website. Empty: all of them.")
    warehouse_id = fields.Many2one('stock.warehouse', domain="[('company_id', '=', company_id)]",
                                   default=lambda self: self.env['stock.warehouse'].search(
                                       [('company_id', '=', self.env.company.id)], limit=1))
    journal_id = fields.Many2one('account.journal', string='Payment Journal',
                                 domain="[('type', 'in', ('bank', 'cash', 'credit')), ('company_id', '=', company_id)]",
                                 default=lambda self: self.env['account.journal'].search(
                                     [('type', '=', 'bank'), ('company_id', '=', self.env.company.id)], limit=1),
                                 help="Journal of the payments of the paid orders. Empty: orders are invoiced, "
                                      "not paid.")
    tax_mode = fields.Selection([('magento', 'Taxes of Magento'), ('odoo', 'Taxes of Odoo')],
                                default='magento', required=True)
    tax_included = fields.Boolean(string='Prices Include Taxes')
    order_status_ids = fields.Many2many(
        'om.magento.order.status', string='Statuses to Import',
        default=lambda self: self.env['om.magento.order.status'].search(
            [('code', 'in', ('pending', 'processing', 'complete'))]))
    product_auto_create = fields.Boolean(string='Create Missing Products', default=True)
    stock_api = fields.Selection([('legacy', 'Stock Items (single source)'), ('msi', 'Inventory Sources (MSI)')],
                                 string='Stock API', default='legacy', required=True)
    msi_source_code = fields.Char(string='Inventory Source', default='default')

    # First imports
    import_products = fields.Boolean(string='Import All Products', default=True,
                                     help="With their categories.")
    import_customers = fields.Boolean(string='Import the Customers')
    import_orders = fields.Boolean(string='Import Orders', default=True)
    order_import_from = fields.Datetime(string='Import Orders From', default=lambda self: fields.Datetime.now(),
                                        help="The orders created in Magento before this date are not imported.")
    export_stock = fields.Boolean(string='Send the Stock',
                                  help="Every 15 minutes, for the linked products.")
    storeview_count = fields.Integer(compute='_compute_storeview_count')

    # guidance: the progress, the links to the admin, what Magento says of each value
    progress = fields.Html(compute='_compute_progress', sanitize=False)
    api_url = fields.Char(string='REST API', compute='_compute_api_url')
    resources_html = fields.Html(compute='_compute_resources', sanitize=False)
    resources_lines = fields.Text(string='Resources, one per line', compute='_compute_resources')
    store_check = fields.Html(readonly=True, sanitize=False)
    connection_check = fields.Html(readonly=True, sanitize=False)

    def _compute_storeview_count(self):
        for wizard in self:
            wizard.storeview_count = len(wizard.store_id.storeview_ids)

    def _steps(self):
        self.ensure_one()
        return STEPS[self.auth_method or 'token']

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
                    '<li class="o_om_magento_stepper_%s"><span class="o_om_magento_stepper_dot">%s</span>'
                    '<span class="o_om_magento_stepper_label">%s</span></li>') % (
                    state, '✓' if state == 'done' else index + 1, labels[step]))
            wizard.progress = Markup('<ol class="o_om_magento_stepper">%s</ol>') % Markup().join(items)

    @api.depends('base_url', 'store_code')
    def _compute_api_url(self):
        for wizard in self:
            url = normalize_base_url(wizard.base_url) if wizard.base_url else ''
            wizard.api_url = f"{url}/rest/{(wizard.store_code or 'all').strip()}/V1/" if url else False

    def _mag_resources(self):
        """ The API resources of the integration, as the tree of Magento 2.4 names them:
        ``[(resource, where in the tree, what Odoo does with it, when it is needed)]``. """
        env = self.env
        actions = env._("Sales › Operations › Orders › Actions")
        msi = env._("with Inventory Sources (MSI) only")
        return [
            ('Magento_Backend::store', env._("Stores › Settings › All Stores"),
             env._("websites, store views, currency"), None),
            ('Magento_Sales::actions_view', f'{actions} › {env._("View")}', env._("read the orders"), None),
            ('Magento_Sales::cancel', f'{actions} › {env._("Cancel")}', env._("cancel orders"), None),
            ('Magento_Sales::invoice', f'{actions} › {env._("Invoice")}', env._("invoice orders"), None),
            ('Magento_Sales::creditmemo', f'{actions} › {env._("Credit Memos")}', env._("refund orders"), None),
            ('Magento_Sales::ship', f'{actions} › {env._("Ship")}', env._("ship orders, with the tracking numbers"),
             None),
            ('Magento_Sales::sales_invoice', env._("Sales › Operations › Invoices"), env._("read the invoices"),
             None),
            ('Magento_Sales::sales_creditmemo', env._("Sales › Operations › Credit Memos"),
             env._("read the credit memos"), None),
            ('Magento_Catalog::catalog', env._("Catalog (the whole branch: Inventory, Products, Categories)"),
             env._("products, images, prices, categories, stock items"), None),
            ('Magento_Customer::customer', env._("Customers"), env._("read the customers"), None),
            ('Magento_Catalog::attributes_attributes', env._("Stores › Attributes › Product"),
             env._("the attributes of the variants"), None),
            ('Magento_InventoryApi::source', env._("Stores › Inventory › Sources"),
             env._("read the sources and their stock"), msi),
            ('Magento_InventoryApi::stock_source_item_assign',
             env._("Stores › Inventory › Stocks › Source Item Assigning"), env._("send the stock of each source"),
             msi),
            ('Magento_CatalogInventory::cataloginventory',
             env._("Stores › Settings › Configuration › Inventory Section"), env._("the stock items"),
             env._("Magento 2.3 and 2.4.0 only")),
        ]

    def _compute_resources(self):
        resources = self._mag_resources()
        rows = Markup('').join(
            Markup('<tr><td><b>%s</b></td><td class="text-muted">%s</td></tr>') % (
                where, f"{what} ({when})" if when else what)
            for _resource, where, what, when in resources)
        html = Markup('<table class="table table-sm o_om_magento_resources mb-1"><tbody>%s</tbody></table>') % rows
        text = '\n'.join(where for _resource, where, _what, _when in resources)
        for wizard in self:
            wizard.resources_html = html
            wizard.resources_lines = text

    @staticmethod
    def _check_html(state, message):
        css, mark = {'ok': ('text-success', '✓'), 'warn': ('text-warning', '!'), 'fail': ('text-danger', '✗')}[state]
        return Markup('<div class="%s mb-1"><b>%s</b> %s</div>') % (css, mark, message)

    def _where(self, resource):
        return next((where for name, where, _what, _when in self._mag_resources() if name == resource), resource)

    # ------------------------------------------------------------
    # LIVE CHECKS
    # ------------------------------------------------------------

    def _mag_check_store(self, url, store_code):
        """ ``(state, message)``: whether the REST API of Magento answers at ``url`` for the store
        code, before any token: a call without token is refused by Magento, in JSON. """
        if not url.startswith('https://'):
            return 'fail', self.env._(
                "%(url)s is not an https address: Odoo sends the access token over https only. Give the https "
                "address of the store.", url=url)
        code = (store_code or 'all').strip()
        client = MagentoClient(url, code, None, sleep=_no_wait, timeout=20)
        try:
            configs = client.get('store/storeConfigs', auth=False)
            if not isinstance(configs, list):
                raise MagentoUserError(self.env._("it did not answer as Magento does"))
        except MagentoAuthError:
            pass  # refused without a token: the API of Magento is there
        except MagentoUserError as e:
            if 'store' in str(e).lower() and 'HTTP 4' in str(e) and 'no Magento REST API' not in str(e):
                return 'fail', self.env._(
                    "Magento refuses the store code %(code)s (it says: %(error)s). Use all (every store view), "
                    "default, or the code of a store view (Stores › Settings › All Stores).", code=code, error=e)
            return 'fail', self.env._(
                "No Magento 2 REST API at %(url)s (%(error)s). Give the address of the store as customers open it, "
                "without /admin or /rest.", url=url, error=e)
        except (MagentoError, UserError, RequestException):
            return 'fail', self.env._(
                "%(url)s cannot be reached right now: check the address, and that the store is online.", url=url)
        return 'ok', self.env._("Magento 2 REST API found at %(api)s.", api=client.url(''))

    @api.onchange('base_url', 'store_code')
    def _onchange_base_url(self):
        if not (self.base_url or '').strip():
            self.store_check = False
            return
        url = normalize_base_url(self.base_url)
        if url != self.base_url:
            self.base_url = url
        self.store_check = self._check_html(*self._mag_check_store(url, self.store_code))

    @api.onchange('base_url', 'store_code', 'auth_method', 'access_token', 'admin_username', 'admin_password')
    def _onchange_credentials(self):
        url = normalize_base_url(self.base_url or '')
        if not url.startswith('https://'):
            self.connection_check = False
            return
        code = (self.store_code or 'all').strip()
        if self.auth_method == 'token':
            token = (self.access_token or '').strip()
            if not token:
                self.connection_check = False
                return
            client = MagentoClient(url, code, lambda refresh: False if refresh else token, sleep=_no_wait,
                                   timeout=20)
        else:
            if not (self.admin_username and self.admin_password):
                self.connection_check = False
                return
            try:
                token = MagentoClient(url, code, None, sleep=_no_wait, timeout=20).post(
                    'integration/admin/token', {'username': self.admin_username, 'password': self.admin_password},
                    auth=False)
            except MagentoAuthError as e:
                self.connection_check = self._check_html('fail', self.env._(
                    "Magento refuses this admin user and password (it says: %(error)s). Check both; an admin with "
                    "two-factor authentication cannot connect this way: use an integration.", error=e))
                return
            except (MagentoError, RequestException):
                self.connection_check = self._check_html('fail', self.env._(
                    "%(url)s cannot be reached right now: check the address, and that the store is online.", url=url))
                return
            except UserError as e:
                self.connection_check = self._check_html('fail', self.env._("Magento says: %(error)s", error=e))
                return
            client = MagentoClient(url, code, lambda refresh: False if refresh else token, sleep=_no_wait,
                                   timeout=20)
        self.connection_check = self._mag_check_token(client, self.auth_method)[1]

    def _mag_check_token(self, client, auth_method='token', stock_api=None):
        """ ``(success, html)``: whether Magento accepts the token, and the API resources Odoo reads
        that the integration is missing, read by read (one item of each list; nothing written). """
        allowed, missing, absent = [], [], []
        for resource, path, field in PROBES:
            params = search_params(page_size=1, fields=f'items[{field}],total_count') if field else None
            try:
                client.get(path, params)
            except MagentoAuthError:
                missing.append(resource)
                continue
            except MagentoUserError as e:
                if resource == 'Magento_InventoryApi::source' and 'Multi-Source Inventory' in str(e):
                    absent.append(resource)
                    continue
                return False, self._check_html('fail', self.env._("Magento says: %(error)s", error=e))
            except (MagentoError, UserError, RequestException):
                return False, self._check_html('fail', self.env._(
                    "%(url)s cannot be reached right now: check the address, and that the store is online.",
                    url=client.base_url))
            allowed.append(resource)
        if not allowed:
            if auth_method == 'admin':
                return False, self._check_html('fail', self.env._(
                    "Magento gave a token to this admin user but refuses it everywhere: give the user a role with "
                    "access to Sales, Catalog, Customers and Stores."))
            return False, self._check_html('fail', Markup('%s<ul class="mb-0"><li>%s</li><li>%s</li><li>%s</li>'
                                                          '</ul>') % (
                self.env._("Magento refuses this token. Check, in this order:"),
                self.env._("it is the Access Token of the integration (not the Consumer Key, Consumer Secret or "
                           "Access Token Secret), copied whole;"),
                self.env._("the integration is active (Activate, then Allow, in System › Extensions › "
                           "Integrations);"),
                self.env._("Magento 2.4.4 and newer: Stores › Settings › Configuration › Services › OAuth › Consumer "
                           "Settings › Allow OAuth Access Tokens to be used as standalone Bearer tokens is set to "
                           "Yes.")))
        checks = [self._check_html('ok', self.env._("Token accepted."))]
        needed = [r for r in missing if not (r == 'Magento_InventoryApi::source' and stock_api == 'legacy')]
        if needed:
            optional = self.env._("(only with the Stock API Inventory Sources)")
            names = Markup(', ').join(
                Markup('<b>%s</b>%s') % (self._where(r), f' {optional}' if r == 'Magento_InventoryApi::source' else '')
                for r in needed)
            todo = self.env._("In System › Extensions › Integrations, edit the integration, tick them in its API "
                              "tab, Save, then Reauthorize it and Allow.") if auth_method == 'token' else \
                self.env._("Give them to the role of the admin user (System › Permissions › User Roles).")
            state = 'warn' if needed == ['Magento_InventoryApi::source'] else 'fail'
            checks.append(self._check_html(state, Markup('%s %s. %s') % (
                self.env._("The token may not use:"), names, todo)))
        else:
            checks.append(self._check_html('ok', self.env._("Every resource Odoo reads is allowed.")))
        if absent and stock_api != 'legacy':
            checks.append(self._check_html('warn', self.env._(
                "The store has no Multi-Source Inventory: choose the Stock API Stock Items on the next pages.")))
        checks.append(self._check_html('warn', self.env._(
            "Odoo cannot check what it writes without changing data: make sure Cancel, Invoice, Credit Memos and "
            "Ship (Sales › Operations › Orders › Actions) and the whole Catalog are ticked.")))
        success = not [r for r in needed if r != 'Magento_InventoryApi::source']
        return success, Markup('').join(checks)

    # ------------------------------------------------------------
    # ONE TASK A PAGE
    # ------------------------------------------------------------

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new', 'name': _("Connect a Magento Store"),
                'context': {'dialog_size': 'extra-large'}}

    def _go(self, step):
        self.step = step
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        steps = self._steps()
        index = steps.index(self.step) if self.step in steps else 0
        return self._go(steps[max(index - 1, 0)])

    def action_store_given(self):
        self.ensure_one()
        url = normalize_base_url(self.base_url)
        if not url.startswith('https://'):
            raise UserError(_("Odoo sends the token over https only: %(url)s is not an https address.",
                              url=url or '""'))
        self.base_url = url
        return self._go('method')

    def action_method_chosen(self):
        self.ensure_one()
        return self._go('integration' if self.auth_method == 'token' else 'credentials')

    def action_integration_ready(self):
        return self._go('credentials')

    def action_connect(self):
        """ Credentials step: save the store, check the token, read the websites. """
        self.ensure_one()
        url = normalize_base_url(self.base_url)
        if not url.startswith('https://'):
            raise UserError(_("Odoo sends the token over https only: %(url)s is not an https address.", url=url))
        vals = {'base_url': url, 'store_code': (self.store_code or 'all').strip(), 'company_id': self.company_id.id,
                'auth_method': self.auth_method}
        if self.auth_method == 'token':
            if not self.access_token:
                raise UserError(_("Set the access token of the integration."))
            vals['access_token'] = self.access_token
        else:
            if not self.admin_username or not self.admin_password:
                raise UserError(_("Set the admin user and password."))
            vals.update(admin_username=self.admin_username, admin_password=self.admin_password)
        store = self.store_id
        if store:
            store.write(vals)
        else:
            # nothing is synchronised before the end of the wizard
            store = self.store_id = self.env['om.magento.store'].create(
                {'name': self.env['om.magento.store']._mag_name_of_url(url), 'setup_pending': True, **vals})
        try:
            store.action_mag_connect()
        except RequestException as e:
            raise UserError(_("%(url)s cannot be reached right now: check the address, and that the store is "
                              "online.", url=url)) from e
        if store.state != 'connected':
            raise UserError(store.last_error or _("Magento refused the connection."))
        if store.workflow_id.journal_id:
            self.journal_id = store.workflow_id.journal_id
        if len(store.website_ids) == 1:
            self.website_id = store.website_ids
        self.step = 'settings'
        return self._reopen()

    def action_settings(self):
        self.ensure_one()
        store = self.store_id
        store.write({
            'website_id': self.website_id.id,
            'warehouse_id': self.warehouse_id.id or store.warehouse_id.id,
            'tax_mode': self.tax_mode,
            'tax_included': self.tax_included,
            'order_status_ids': [fields.Command.set(self.order_status_ids.ids)],
            'product_auto_create': self.product_auto_create,
            'stock_api': self.stock_api,
            'msi_source_code': self.msi_source_code or 'default',
        })
        store.workflow_id.write({'journal_id': self.journal_id.id, 'register_payment': bool(self.journal_id)})
        self.step = 'imports'
        return self._reopen()

    def action_finish(self):
        self.ensure_one()
        store = self.store_id
        store.write({'order_import_from': self.order_import_from, 'stock_export': self.export_stock,
                     'order_auto_import': self.import_orders, 'product_auto_import': self.import_products,
                     'customer_auto_import': self.import_customers, 'setup_pending': False})
        store._mag_start_imports(products=self.import_products, customers=self.import_customers,
                                 orders=self.import_orders, stock=self.export_stock)
        return {'type': 'ir.actions.act_window', 'res_model': 'om.magento.store', 'res_id': store.id,
                'view_mode': 'form', 'target': 'current'}
