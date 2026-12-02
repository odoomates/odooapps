from odoo import _, fields, models
from odoo.exceptions import UserError

from ..tools import normalize_base_url


class OmMagentoSetupWizard(models.TransientModel):
    """ Connect a store in three steps: the store and its token, the Odoo settings, the first imports. """
    _name = 'om.magento.setup.wizard'
    _description = 'Connect a Magento Store'

    step = fields.Selection([('credentials', 'Store'), ('settings', 'Settings'), ('imports', 'First Imports')],
                            default='credentials', required=True)
    store_id = fields.Many2one('om.magento.store')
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
    export_stock = fields.Boolean(string='Send the Stock', default=True,
                                  help="Every 15 minutes, for the linked products.")
    storeview_count = fields.Integer(compute='_compute_storeview_count')

    def _compute_storeview_count(self):
        for wizard in self:
            wizard.storeview_count = len(wizard.store_id.storeview_ids)

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new', 'name': _("Connect a Magento Store")}

    def action_connect(self):
        """ Store step: save the store, check the token, read the websites. """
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
            store = self.store_id = self.env['om.magento.store'].create(
                {'name': self.env['om.magento.store']._mag_name_of_url(url), **vals})
        store.action_mag_connect()
        if store.state != 'connected':
            raise UserError(store.last_error or _("Magento refused the connection."))
        if store.workflow_id.journal_id:
            self.journal_id = store.workflow_id.journal_id
        if len(store.website_ids) == 1:
            self.website_id = store.website_ids
        self.step = 'settings'
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.step = {'imports': 'settings', 'settings': 'credentials'}.get(self.step, 'credentials')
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
                     'order_auto_import': self.import_orders})
        store._mag_start_imports(products=self.import_products, customers=self.import_customers,
                                 orders=self.import_orders, stock=self.export_stock)
        return {'type': 'ir.actions.act_window', 'res_model': 'om.magento.store', 'res_id': store.id,
                'view_mode': 'form', 'target': 'current'}
