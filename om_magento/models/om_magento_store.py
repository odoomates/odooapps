import hmac
import logging
import math
import secrets
import time
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.om_connector_base.tools import crypto, verify_hmac_sha256

from ..tools import MagentoClient, normalize_base_url
from ..tools.client import quote_sku, search_params

_logger = logging.getLogger(__name__)

WEBHOOK_ROUTE = '/om_magento/webhook/%s'
WEIGHT_TO_KG = {'kgs': 1.0, 'lbs': 0.45359237}
# admin tokens by store, while they are valid: {store id: (token, valid until)}
ADMIN_TOKENS = {}
ADMIN_TOKEN_LIFETIME = 3 * 3600


class OmMagentoStore(models.Model):
    """ A Magento 2 store connected to Odoo. Magento Open Source sends no webhooks: Odoo asks it for
    what changed since the last time, by scheduled jobs. """
    _name = 'om.magento.store'
    _description = 'Magento Store'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'om.connector.backend.mixin']
    _order = 'sequence, name'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, tracking=True)
    base_url = fields.Char(string='Store Address', required=True, tracking=True,
                           help="The address of the Magento store, e.g. https://shop.example.com")
    store_code = fields.Char(
        string='Store Code', required=True, default='all', tracking=True,
        help="The store view in the address of the API (/rest/<code>/V1): all for the values of every store view, "
             "default for the default store view.")
    state = fields.Selection([
        ('draft', 'Not Connected'),
        ('connected', 'Connected'),
        ('error', 'Error'),
    ], default='draft', required=True, readonly=True, tracking=True, copy=False)
    last_error = fields.Text(readonly=True, copy=False)
    setup_pending = fields.Boolean(
        string='Setup in Progress', copy=False,
        help="Set while the setup wizard runs: no scheduled import or export starts until the wizard is finished or "
             "the synchronisation is started from the store.")

    # Credentials, stored encrypted
    auth_method = fields.Selection([
        ('token', 'Integration Access Token'),
        ('admin', 'Admin User'),
    ], string='Connect With', default='token', required=True,
        help="Integration Access Token: made in System > Extensions > Integrations; it does not expire.\n"
             "Admin User: a user name and password of the Magento admin; Odoo asks for a token every few hours. Not "
             "possible while the two-factor authentication of the admin is on.")
    access_token = fields.Char(groups='om_magento.group_om_magento_manager', copy=False,
                               compute='_compute_secrets', inverse='_inverse_access_token',
                               help="The Access Token of an integration of Magento (System > Extensions > "
                                    "Integrations), with access to the resources Odoo uses.")
    access_token_encrypted = fields.Char(groups='base.group_system', copy=False)
    admin_username = fields.Char(string='Admin User', groups='om_magento.group_om_magento_manager', copy=False)
    admin_password = fields.Char(groups='om_magento.group_om_magento_manager', copy=False,
                                 compute='_compute_secrets', inverse='_inverse_admin_password')
    admin_password_encrypted = fields.Char(groups='base.group_system', copy=False)
    secret_key_source = fields.Selection([
        ('config', 'Odoo configuration file (om_connector_key)'),
        ('database', 'Secret of the database'),
    ], string='Encryption Key', compute='_compute_secret_key_source')

    # Websites and store views, read when connecting
    website_ids = fields.One2many('om.magento.website', 'store_id', string='Websites')
    storeview_ids = fields.One2many('om.magento.storeview', 'store_id', string='Store Views')
    website_id = fields.Many2one('om.magento.website', string='Website', domain="[('store_id', '=', id)]",
                                 help="Only the orders, products and customers of this website. Empty: all of them.")
    base_currency_id = fields.Many2one('res.currency', string='Store Currency', readonly=True, copy=False)
    weight_unit = fields.Selection([('kgs', 'kg'), ('lbs', 'lbs')], string='Weight Unit', default='kgs',
                                   readonly=True, copy=False)
    store_timezone = fields.Char(string='Store Timezone', readonly=True, copy=False)

    # Orders
    warehouse_id = fields.Many2one('stock.warehouse', required=True, check_company=True,
                                   default=lambda self: self._default_warehouse(),
                                   help="The warehouse of the orders, and the one whose stock is sent.")
    team_id = fields.Many2one('crm.team', string='Sales Team', check_company=True)
    user_id = fields.Many2one('res.users', string='Salesperson', domain="[('share', '=', False)]")
    responsible_id = fields.Many2one('res.users', string='Responsible', domain="[('share', '=', False)]",
                                     help="Gets an activity when a job fails.")
    payment_ids = fields.One2many('om.magento.payment', 'store_id', string='Payment Methods')
    workflow_id = fields.Many2one('om.connector.order.workflow', string='Default Workflow', check_company=True,
                                  help="What Odoo does with the orders paid with a payment method it meets the first "
                                       "time: confirm, invoice, register the payment.")
    order_rule_ids = fields.One2many('om.magento.order.rule', 'store_id', string='Order Rules')
    order_status_ids = fields.Many2many(
        'om.magento.order.status', string='Statuses to Import',
        default=lambda self: self.env['om.magento.order.status'].search([('code', 'in', (
            'pending', 'processing', 'complete'))]),
        help="The orders in these statuses are imported; an order imported before follows its status whatever it "
             "is. Pending Payment orders are not paid yet.")
    order_auto_import = fields.Boolean(string='Import Orders Automatically', default=True,
                                       help="Every 15 minutes: Magento Open Source sends no webhooks.")
    order_import_from = fields.Datetime(string='Import Orders From',
                                        help="The orders created in Magento before this date are not imported. The "
                                             "orders imported or linked before keep receiving their changes, whatever "
                                             "their date.")
    order_cursor = fields.Datetime(string='Orders Changed Up To', copy=False,
                                   help="The orders changed in Magento after this date are fetched at the next import. "
                                        "Set it back to fetch older orders again.")
    order_last_sync = fields.Datetime(string='Orders Imported On', readonly=True, copy=False)
    order_use_magento_number = fields.Boolean(string='Use the Magento Order Number',
                                              help="The sale orders are named after the Magento order number.")
    order_prefix = fields.Char(string='Order Prefix', help="Put before the Magento order number, e.g. MG.")
    comment_import = fields.Boolean(
        string='Import Comments as Notes',
        help="The comments of the Magento orders (status history), invoices and credit memos become internal notes "
             "on the sale order, or on the invoice or credit note linked to them; each comment once.")
    order_deliver_complete = fields.Boolean(
        string='Deliver Complete Orders', default=True,
        help="An order already complete (shipped) in Magento when it reaches Odoo is delivered in Odoo.")
    cancel_push = fields.Boolean(
        string='Cancel in Magento', default=True,
        help="A Magento order cancelled in Odoo is cancelled in Magento too, while Magento allows it (not invoiced "
             "nor shipped there).")
    tax_mode = fields.Selection([
        ('magento', 'Taxes of Magento'),
        ('odoo', 'Taxes of Odoo'),
    ], string='Order Taxes', default='magento', required=True,
        help="Taxes of Magento: each line gets an Odoo tax of the rate charged by Magento, found or created.\n"
             "Taxes of Odoo: each line gets the taxes of its product and the fiscal position of the customer.")
    tax_included = fields.Boolean(
        string='Prices Include Taxes',
        help="As Magento > Stores > Configuration > Sales > Tax > Calculation Settings > Catalog Prices: the order "
             "lines get the prices with taxes, and taxes included in the price.")
    tax_account_id = fields.Many2one('account.account', string='Account of the New Taxes', check_company=True,
                                     help="The tax account of the taxes made for the Magento rates. Empty: the "
                                          "account of the tax group.")
    shipping_product_id = fields.Many2one('product.product', string='Shipping Product', required=True,
                                          default=lambda self: self.env.ref('om_magento.product_magento_shipping',
                                                                            raise_if_not_found=False))
    custom_product_id = fields.Many2one('product.product', string='Product of Unknown Items', required=True,
                                        default=lambda self: self.env.ref('om_magento.product_magento_custom',
                                                                          raise_if_not_found=False),
                                        help="For the order lines whose product is not in Odoo and cannot be imported "
                                             "(a bundle, a removed product).")
    refund_adjustment_product_id = fields.Many2one(
        'product.product', string='Refund Adjustment Product', required=True,
        default=lambda self: self.env.ref('om_magento.product_magento_refund_adjustment', raise_if_not_found=False))
    discount_product_id = fields.Many2one(
        'product.product', string='Discount Product', required=True,
        default=lambda self: self.env.ref('om_connector_base.product_connector_discount', raise_if_not_found=False),
        help="The product of the discount lines: a discount of Magento is a line of its own right after the line "
             "it discounts, with the taxes of that line. The income account of this product is where the "
             "discounts are posted (e.g. 709 in France).")
    order_count = fields.Integer(compute='_compute_counts', string='Orders')

    # Credit memos
    refund_import = fields.Boolean(string='Import Credit Memos', default=True,
                                   help="A credit memo made in Magento becomes a paid credit note.")
    refund_create_return = fields.Boolean(string='Return Refunded Products',
                                          help="Also returns the refunded products to stock.")
    refund_validate_return = fields.Boolean(string='Validate the Return')
    refund_post = fields.Boolean(
        string='Post Imported Credit Notes', default=True,
        help="The credit notes made from the Magento credit memos are posted. Unticked: they stay in draft for "
             "you to check and post. A credit note whose invoice is not certain, or whose amounts are not those "
             "of Magento, always stays in draft.")

    # Products
    product_auto_create = fields.Boolean(string='Create Missing Products', default=True,
                                         help="Creates the Odoo products of the Magento products whose SKU is not an "
                                              "Internal Reference of Odoo.")
    product_auto_import = fields.Boolean(string='Import Products Every Day', default=True)
    product_cursor = fields.Datetime(string='Products Changed Up To', copy=False)
    product_last_sync = fields.Datetime(string='Products Imported On', readonly=True, copy=False)
    category_import = fields.Boolean(string='Import Categories', default=True,
                                     help="The categories of Magento become product categories of Odoo, with their "
                                          "parents; a new product gets the category of Magento.")
    product_count = fields.Integer(compute='_compute_counts', string='Products')

    # Customers
    customer_auto_import = fields.Boolean(string='Import Customers Every Day', default=True)
    customer_cursor = fields.Datetime(string='Customers Changed Up To', copy=False)
    customer_last_sync = fields.Datetime(string='Customers Imported On', readonly=True, copy=False)

    # Stock
    stock_export = fields.Boolean(string='Send Stock to Magento', default=True,
                                  help="Sends the stock of the warehouse every 15 minutes.")
    stock_api = fields.Selection([
        ('legacy', 'Stock Items (single source)'),
        ('msi', 'Inventory Sources (MSI)'),
    ], string='Stock API', default='legacy', required=True,
        help="Stock Items: the quantity of each product, for the stores with one stock.\nInventory Sources: the "
             "quantity of each product in one source of the Multi-Source Inventory of Magento.")
    msi_source_code = fields.Char(string='Inventory Source', default='default',
                                  help="The code of the Magento source that gets the stock of the warehouse.")
    stock_field = fields.Selection([
        ('free_qty', 'Free to Use (on hand minus reserved)'),
        ('qty_available', 'On Hand'),
        ('virtual_available', 'Forecasted'),
    ], string='Stock Sent', default='free_qty', required=True)
    stock_last_sync = fields.Datetime(string='Stock Sent On', readonly=True, copy=False)

    # Shipments and invoices
    shipment_push = fields.Boolean(
        string='Ship in Magento', default=True,
        help="A delivery validated in Odoo makes a shipment of its products in Magento, with its tracking number.")
    shipment_notify = fields.Boolean(string='Email the Shipment', default=True,
                                     help="Magento emails the shipment and its tracking number to the customer.")
    invoice_push = fields.Boolean(
        string='Invoice in Magento',
        help="A posted Odoo invoice of an order not invoiced in Magento makes its invoice in Magento (offline, no "
             "payment captured): for the payment methods Magento leaves to invoice, such as bank transfers.")
    shipping_ids = fields.One2many('om.magento.shipping', 'store_id', string='Shipping Methods')
    source_ids = fields.One2many('om.magento.source', 'store_id', string='Inventory Sources')
    stock_import_apply = fields.Boolean(string='Apply the Imported Stock',
                                        help="Import Stock sets the counted quantities; ticked, it also applies them.")

    # Refunds to Magento
    refund_push = fields.Boolean(
        string='Refund in Magento',
        help="A credit note posted in Odoo for a Magento order makes its credit memo in Magento. The credit memos "
             "imported from Magento are never sent back.")
    refund_online = fields.Boolean(
        string='Refund through the Payment Gateway',
        help="The credit memo is made on the invoice of Magento and refunds the money through its payment method, "
             "when it can. Unticked: an offline credit memo.")
    refund_return_stock = fields.Boolean(string='Back to Stock in Magento', default=True,
                                         help="The refunded products go back to the stock of Magento.")
    refund_notify = fields.Boolean(string='Email the Credit Memo')

    # Product export and prices
    export_attribute_set_id = fields.Integer(
        string='Attribute Set', default=4,
        help="The ID of the attribute set of the products created in Magento (4: Default). The configurable "
             "attributes must be in this set.")
    export_root_category_id = fields.Integer(
        string='Root Category', default=2,
        help="The ID of the Magento category under which the categories of the exported products are made "
             "(2: Default Category).")
    export_category = fields.Boolean(string='Send the Category', default=True,
                                     help="The product category of Odoo becomes a Magento category, with its parents "
                                          "(the top category of Odoo, such as All, left out).")
    export_status = fields.Selection([('1', 'Enabled'), ('2', 'Disabled')], string='Status of New Products',
                                     default='2', required=True)
    export_visibility = fields.Selection([
        ('4', 'Catalog, Search'), ('2', 'Catalog'), ('3', 'Search'), ('1', 'Not Visible Individually'),
    ], string='Visibility of New Products', default='4', required=True)
    attribute_ids = fields.One2many('om.magento.attribute', 'store_id', string='Attributes')
    field_map_ids = fields.One2many('om.magento.field.map', 'store_id', string='Field Mapping')
    price_pricelist_id = fields.Many2one('product.pricelist', string='Price List', check_company=True,
                                         help="The base price of the products in Magento. Empty: the sales price. A "
                                              "website with a price list of its own gets its prices.")
    price_auto_export = fields.Boolean(string='Send Prices Every Day')
    price_last_sync = fields.Datetime(string='Prices Sent On', readonly=True, copy=False)

    # Webhooks
    webhook_enabled = fields.Boolean(
        string='Receive Webhooks',
        help="Adobe Commerce webhooks, or an extension of Magento, post the changed orders, products and customers "
             "to Odoo at once. The scheduled imports keep running, to catch what a webhook missed.")
    webhook_secret = fields.Char(groups='om_magento.group_om_magento_manager', copy=False,
                                 compute='_compute_secrets', inverse='_inverse_webhook_secret',
                                 help="Signs the webhooks: an HMAC-SHA256 of the body in X-Om-Webhook-Signature, or "
                                      "this secret in X-Om-Webhook-Token. Made by Odoo.")
    webhook_secret_encrypted = fields.Char(groups='base.group_system', copy=False)
    webhook_base_url = fields.Char(string='Odoo Public URL',
                                   help="The address Magento posts the webhooks to, when it is not the address of this "
                                        "Odoo. Empty: the web.base.url of Odoo.")
    webhook_url = fields.Char(string='Webhook Address', compute='_compute_webhook_url')

    # B2B (Adobe Commerce)
    b2b_companies = fields.Boolean(
        string='Import Companies',
        help="Adobe Commerce B2B: the company of a customer becomes a company contact in Odoo, the customer one of "
             "its people. Magento Open Source has no companies.")

    _base_url_company_unique = models.Constraint(
        'unique (base_url, store_code, company_id)', "This store is already connected in this company.")

    @api.model
    def _default_warehouse(self):
        return self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)

    def _compute_counts(self):
        products = dict(self.env['om.magento.product.template']._read_group(
            [('store_id', 'in', self.ids)], ['store_id'], ['__count']))
        orders = dict(self.env['sale.order']._read_group(
            [('mag_store_id', 'in', self.ids)], ['mag_store_id'], ['__count']))
        for store in self:
            store.product_count = products.get(store, 0)
            store.order_count = orders.get(store, 0)

    @api.depends('access_token_encrypted', 'admin_password_encrypted', 'webhook_secret_encrypted')
    def _compute_secrets(self):
        for store in self:
            sudo = store.sudo()
            store.access_token = crypto.decrypt(self.env, sudo.access_token_encrypted)
            store.admin_password = crypto.decrypt(self.env, sudo.admin_password_encrypted)
            store.webhook_secret = crypto.decrypt(self.env, sudo.webhook_secret_encrypted)

    def _inverse_webhook_secret(self):
        for store in self:
            store.sudo().webhook_secret_encrypted = crypto.encrypt(self.env, store.webhook_secret)

    @api.depends('webhook_base_url')
    def _compute_webhook_url(self):
        base_url = self.get_base_url()
        for store in self:
            root = (store.webhook_base_url or base_url).rstrip('/')
            store.webhook_url = f'{root}{WEBHOOK_ROUTE % store.id}' if store.id else False

    def _inverse_access_token(self):
        for store in self:
            store.sudo().access_token_encrypted = crypto.encrypt(self.env, (store.access_token or '').strip())

    def _inverse_admin_password(self):
        for store in self:
            store.sudo().admin_password_encrypted = crypto.encrypt(self.env, store.admin_password or '')
            ADMIN_TOKENS.pop(store.id, None)

    def _compute_secret_key_source(self):
        source = crypto.key_source(self.env)
        for store in self:
            store.secret_key_source = source

    @api.onchange('base_url')
    def _onchange_base_url(self):
        if self.base_url:
            self.base_url = normalize_base_url(self.base_url)
            if not self.name:
                self.name = self._mag_name_of_url(self.base_url)

    @api.model
    def _mag_name_of_url(self, url):
        host = url.split('://', 1)[-1].split('/')[0]
        return host.removeprefix('www.').split('.')[0].replace('-', ' ').title()

    @api.constrains('base_url')
    def _check_base_url(self):
        for store in self:
            if not (store.base_url or '').startswith('https://'):
                raise ValidationError(_("Odoo sends the access token over https only: %(url)s is not an https "
                                        "address.", url=store.base_url))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('base_url'):
                vals['base_url'] = normalize_base_url(vals['base_url'])
        stores = super().create(vals_list)
        for store in stores:
            if not store.workflow_id:
                store.workflow_id = store._mag_default_workflow()
            if not store.sudo().webhook_secret:
                store.sudo().webhook_secret = secrets.token_urlsafe(32)
        return stores

    def write(self, vals):
        if vals.get('base_url'):
            vals['base_url'] = normalize_base_url(vals['base_url'])
        if {'base_url', 'store_code', 'auth_method', 'admin_username'} & set(vals):
            for store in self:
                ADMIN_TOKENS.pop(store.id, None)
        return super().write(vals)

    def _mag_default_workflow(self):
        self.ensure_one()
        journal = self.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', self.company_id.id)], limit=1)
        return self.env['om.connector.order.workflow'].sudo().create({
            'name': _("%(store)s: paid orders", store=self.name),
            'company_id': self.company_id.id,
            'journal_id': journal.id,
            'register_payment': bool(journal),
        })

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------

    def _mag_token(self, refresh=False):
        """ The bearer token of the store: its integration token, or a token of its admin user. """
        self.ensure_one()
        store = self.sudo()
        if store.auth_method == 'token':
            if refresh:
                return False
            if not store.access_token:
                raise UserError(_("Set the access token of %(store)s.", store=store.name))
            return store.access_token
        cached = ADMIN_TOKENS.get(store.id)
        if cached and not refresh and cached[1] > time.time():
            return cached[0]
        if not store.admin_username or not store.admin_password:
            raise UserError(_("Set the admin user and password of %(store)s.", store=store.name))
        client = MagentoClient(store.base_url, store.store_code, None)
        token = client.post('integration/admin/token', {'username': store.admin_username,
                                                        'password': store.admin_password}, auth=False)
        if not token or not isinstance(token, str):
            raise UserError(_("Magento gave no token for the admin user of %(store)s.", store=store.name))
        ADMIN_TOKENS[store.id] = (token, time.time() + ADMIN_TOKEN_LIFETIME)
        return token

    def _mag_client(self):
        self.ensure_one()
        return MagentoClient(self.base_url, self.store_code, self._mag_token)

    def _mag_get(self, path, params=None):
        return self._mag_client().get(path, params)

    def _mag_post(self, path, data=None):
        return self._mag_client().post(path, data)

    def _mag_put(self, path, data=None):
        return self._mag_client().put(path, data)

    def _mag_search(self, path, filters=(), sort=None, fields=None, page_size=None):
        page_size = page_size or self.env.context.get('om_magento_page_size') or 100
        return self._mag_client().search(path, filters, sort=sort, fields=fields, page_size=page_size)

    @staticmethod
    def _mag_date(value):
        """ An Odoo datetime (UTC) as Magento writes its dates (UTC too). """
        return fields.Datetime.to_datetime(value).strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def _mag_parse_date(value):
        """ A date of Magento (``2026-11-16 09:00:00``, UTC) as an Odoo datetime. """
        if not value:
            return False
        try:
            return fields.Datetime.to_datetime(str(value)[:19].replace('T', ' '))
        except ValueError:
            return False

    def _mag_weight_kg(self, value):
        self.ensure_one()
        try:
            return float(value or 0.0) * WEIGHT_TO_KG.get(self.weight_unit or 'kgs', 1.0)
        except (TypeError, ValueError):
            return 0.0

    def _mag_storeview_ids(self):
        """ The Magento IDs of the store views of the website of the store; empty: all of them. """
        self.ensure_one()
        if not self.website_id:
            return []
        return [int(v.external_id) for v in self.storeview_ids if v.website_id == self.website_id]

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def action_mag_connect(self):
        """ Check the token, and read the websites, store views and settings of the store. """
        for store in self:
            try:
                store._mag_import_websites()
            except UserError as e:
                store.write({'state': 'error', 'last_error': str(e)})
                return self._mag_notification(str(e), kind='danger')
            store.write({'state': 'connected', 'last_error': False})
            store.message_post(body=_("Connected to %(url)s: %(count)s store view(s).", url=store.base_url,
                                      count=len(store.storeview_ids)))
        return self._mag_notification(_("Connected to Magento."))

    def _mag_import_websites(self):
        """ The websites and store views of Magento, and the currency, weight unit and timezone of the
        store views. """
        self.ensure_one()
        websites = self._mag_get('store/websites') or []
        views = self._mag_get('store/storeViews') or []
        configs = self._mag_get('store/storeConfigs') or []
        Website = self.env['om.magento.website']
        View = self.env['om.magento.storeview']
        by_id = {}
        for website in websites:
            if not website.get('id'):
                continue  # the admin website (0)
            by_id[website['id']] = Website._mag_sync(self, website['id'], {
                'name': website.get('name') or website.get('code'), 'code': website.get('code')})
        configs_by_id = {c.get('id'): c for c in configs}
        for view in views:
            if not view.get('id'):
                continue
            config = configs_by_id.get(view['id']) or {}
            View._mag_sync(self, view['id'], {
                'name': view.get('name') or view.get('code'),
                'code': view.get('code'),
                'website_id': by_id.get(view.get('website_id'), Website).id,
                'is_active': bool(view.get('is_active', True)),
                'currency_code': config.get('base_currency_code') or False,
            })
        main = next((c for c in configs if c.get('code') == self.store_code), None) or (configs[:1] or [{}])[0]
        currency = self.env['res.currency'].with_context(active_test=False).search(
            [('name', '=', main.get('base_currency_code'))], limit=1) if main.get('base_currency_code') else False
        weight = main.get('weight_unit')
        self.write({
            'base_currency_id': currency.id if currency else False,
            'weight_unit': weight if weight in WEIGHT_TO_KG else 'kgs',
            'store_timezone': main.get('timezone') or False,
        })
        return len(by_id)

    def action_mag_import_websites(self):
        self._mag_ensure_connected()
        for store in self:
            store._mag_import_websites()
        return self._mag_notification(_("Websites and store views are up to date."))

    def _mag_notification(self, message, kind='success'):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'message': message, 'type': kind, 'next': {'type': 'ir.actions.act_window_close'}},
        }

    def action_mag_start_sync(self):
        """ Start the scheduled imports and exports of a store whose setup was not finished. """
        self._mag_ensure_connected()
        self.setup_pending = False
        return self._mag_notification(_("The synchronisation is started."), kind='info')

    def _mag_ensure_connected(self):
        for store in self:
            if store.state != 'connected':
                raise UserError(_("Connect %(store)s to Magento first.", store=store.name))

    # ------------------------------------------------------------------
    # Orders: pricelist and taxes
    # ------------------------------------------------------------------

    def _mag_pricelist(self, currency_code):
        return self._connector_pricelist(currency_code, _("Magento"))

    def _mag_taxes(self, rates, included):
        """ The Odoo sale taxes of ``rates`` (``[(percent, label)]``), found or created. """
        return self._connector_taxes(rates, included, self.tax_account_id)

    # ------------------------------------------------------------------
    # Polling: what changed since the cursor
    # ------------------------------------------------------------------

    def _mag_since(self, cursor, start_from=None, default_days=None):
        """ The date to fetch the changes from: the cursor, never before ``start_from``. """
        dates = [d for d in (cursor, start_from) if d]
        if dates:
            return max(dates)
        return fields.Datetime.now() - timedelta(days=default_days) if default_days else False

    def _mag_changes(self, path, since, filters=(), fields=None):
        """ The items of ``path`` changed at or after ``since`` (all of them without ``since``), oldest
        first, and the newest ``updated_at`` met: ``(items, newest)``. The items changed in the same
        second as the cursor are fetched again the next time; their jobs are not made twice. """
        filters = list(filters)
        if since:
            filters.append(('updated_at', self._mag_date(since), 'gteq'))
        newest = since
        items = []
        for item in self._mag_search(path, filters, sort=('updated_at', 'ASC'), fields=fields):
            items.append(item)
            updated = self._mag_parse_date(item.get('updated_at'))
            if updated and (not newest or updated > newest):
                newest = updated
        return items, newest

    def _mag_connected(self):
        return self.search([('state', '=', 'connected'), ('setup_pending', '=', False)])

    @api.model
    def _connector_syncs(self):
        return [
            {'key': 'orders', 'label': _("Import the changed orders"), 'method': '_mag_schedule_orders',
             'field': 'order_auto_import', 'interval_number': 15, 'interval_type': 'minutes',
             'cron': 'om_magento.ir_cron_om_magento_import_orders'},
            {'key': 'stock', 'label': _("Send the stock"), 'method': '_mag_schedule_stock',
             'field': 'stock_export', 'interval_number': 15, 'interval_type': 'minutes',
             'cron': 'om_magento.ir_cron_om_magento_export_stock'},
            {'key': 'products', 'label': _("Import the changed products"), 'method': '_mag_schedule_products',
             'field': 'product_auto_import', 'interval_number': 1, 'interval_type': 'days',
             'cron': 'om_magento.ir_cron_om_magento_import_products'},
            {'key': 'customers', 'label': _("Import the changed customers"), 'method': '_mag_schedule_customers',
             'field': 'customer_auto_import', 'interval_number': 1, 'interval_type': 'days',
             'cron': 'om_magento.ir_cron_om_magento_import_customers'},
            {'key': 'prices', 'label': _("Send the prices"), 'method': '_mag_schedule_prices',
             'field': 'price_auto_export', 'interval_number': 1, 'interval_type': 'days',
             'cron': 'om_magento.ir_cron_om_magento_export_prices'},
        ]

    @api.model
    def _connector_setup_action(self):
        return self.env['ir.actions.act_window']._for_xml_id('om_magento.om_magento_setup_wizard_action')

    def _mag_schedule_orders(self):
        for store in self.filtered(lambda s: s.state == 'connected' and not s.setup_pending and s.order_auto_import):
            store._connector_enqueue_once('_connector_job_mag_fetch_orders', name=_("Look for changed orders"))

    def _mag_schedule_products(self):
        for store in self.filtered(lambda s: s.state == 'connected' and not s.setup_pending and s.product_auto_import):
            store._connector_enqueue_once('_connector_job_mag_fetch_products', name=_("Look for changed products"))

    def _mag_schedule_customers(self):
        for store in self.filtered(lambda s: s.state == 'connected' and not s.setup_pending and s.customer_auto_import):
            store._connector_enqueue_once('_connector_job_mag_fetch_customers', name=_("Look for changed customers"))

    def _mag_schedule_stock(self):
        for store in self.filtered(lambda s: s.state == 'connected' and not s.setup_pending and s.stock_export):
            store._connector_enqueue_once('_connector_job_mag_export_stock', name=_("Send the stock"))

    def _mag_schedule_prices(self):
        for store in self.filtered(lambda s: s.state == 'connected' and not s.setup_pending and s.price_auto_export):
            store._connector_enqueue_once('_connector_job_mag_export_prices', name=_("Send the prices"))

    # the scheduled actions of the connector before the engine ran the syncs (Sync Schedule of the
    # store): kept for databases where one is still on
    @api.model
    def _cron_mag_import_orders(self):
        self._mag_connected()._mag_schedule_orders()

    @api.model
    def _cron_mag_import_products(self):
        self._mag_connected()._mag_schedule_products()

    @api.model
    def _cron_mag_import_customers(self):
        self._mag_connected()._mag_schedule_customers()

    @api.model
    def _cron_mag_export_stock(self):
        self._mag_connected()._mag_schedule_stock()

    def action_mag_import_orders(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_fetch_orders', name=_("Look for changed orders"))
        return self._mag_notification(_("The orders are being imported: follow it in Jobs."), kind='info')

    def action_mag_import_products(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_fetch_products', {'full': True},
                                          name=_("Import all products"))
        return self._mag_notification(_("The products are being imported: follow it in Jobs."), kind='info')

    def action_mag_import_categories(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_import_categories', model_name='om.magento.category',
                                          name=_("Import the categories"))
        return self._mag_notification(_("The categories are being imported: follow it in Jobs."), kind='info')

    def action_mag_import_customers(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_fetch_customers', {'full': True},
                                          name=_("Import all customers"))
        return self._mag_notification(_("The customers are being imported: follow it in Jobs."), kind='info')

    def action_mag_export_stock(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_export_stock', {'full': True},
                                          name=_("Send all the stock"))
        return self._mag_notification(_("The stock is being sent: follow it in Jobs."), kind='info')

    def _mag_start_imports(self, products=False, customers=False, orders=False, stock=False):
        """ The first imports chosen in the setup wizard; the categories come before the products. """
        self.ensure_one()
        if products and self.category_import:
            self.action_mag_import_categories()
        if products:
            self.action_mag_import_products()
        if customers:
            self.action_mag_import_customers()
        if orders:
            self.action_mag_import_orders()
        if stock:
            self.action_mag_export_stock()

    @api.model
    def _connector_job_mag_fetch_orders(self, job):
        """ Queue one job per order changed in Magento since the cursor: those in a status to import,
        and those imported before. """
        store = job.backend
        # the cursor follows the date of change; Import Orders From is a date of creation: an order
        # created after it is changed after it too, so the first fetch starts there
        since = store._mag_since(store.order_cursor or store.order_import_from, default_days=7)
        filters = []
        if views := store._mag_storeview_ids():
            filters.append(('store_id', ','.join(map(str, views)), 'in'))
        orders, newest = store._mag_changes('orders', since, filters,
                                            fields='entity_id,increment_id,state,status,created_at,updated_at')
        statuses = set(store.order_status_ids.mapped('code'))
        known = set(self.env['sale.order'].search([('mag_store_id', '=', store.id)]).mapped('mag_order_id'))
        count = 0
        for order in orders:
            if str(order['entity_id']) in known:
                pass  # imported or linked before: follows its changes, whatever its status or date
            elif order.get('status') not in statuses:
                continue
            elif store.order_import_from and (created := store._mag_parse_date(order.get('created_at'))) \
                    and created < store.order_import_from:
                continue
            store._connector_enqueue(
                '_connector_job_mag_import_order', {'id': order['entity_id'], 'updated_at': order.get('updated_at')},
                model_name='sale.order', name=_("Order %(number)s", number=order.get('increment_id') or order['entity_id']),
                dedupe_key=f"order:{order['entity_id']}")
            count += 1
        store.write({'order_cursor': newest, 'order_last_sync': fields.Datetime.now()})
        return _("%(count)s order(s) to import", count=count)

    @api.model
    def _connector_job_mag_fetch_products(self, job):
        """ Queue one job per product changed in Magento since the cursor (all of them the first time,
        or when asked). The configurable products run before the simple ones, which may be their
        variants. """
        store = job.backend
        full = (job.payload or {}).get('full')
        since = False if full else store.product_cursor
        products, newest = store._mag_changes('products', since, fields='id,sku,name,type_id,updated_at')
        count = 0
        for product in products:
            store._connector_enqueue(
                '_connector_job_mag_import_product', {'sku': product['sku'], 'updated_at': product.get('updated_at')},
                model_name='om.magento.product.template',
                name=_("Product %(name)s", name=product.get('name') or product['sku']),
                dedupe_key=f"product:{product['id']}",
                priority=19 if product.get('type_id') == 'configurable' else 20)
            count += 1
        store.write({'product_cursor': newest, 'product_last_sync': fields.Datetime.now()})
        return _("%(count)s product(s) to import", count=count)

    @api.model
    def _connector_job_mag_fetch_customers(self, job):
        store = job.backend
        full = (job.payload or {}).get('full')
        filters = []
        if store.website_id:
            filters.append(('website_id', store.website_id.external_id, 'eq'))
        customers, newest = store._mag_changes('customers/search', False if full else store.customer_cursor, filters)
        count = 0
        for customer in customers:
            store._connector_enqueue(
                '_connector_job_mag_import_customer', {'id': customer['id'], 'data': customer},
                model_name='om.magento.customer',
                name=_("Customer %(email)s", email=customer.get('email') or customer['id']),
                dedupe_key=f"customer:{customer['id']}", priority=30)
            count += 1
        store.write({'customer_cursor': newest, 'customer_last_sync': fields.Datetime.now()})
        return _("%(count)s customer(s) to import", count=count)

    # ------------------------------------------------------------------
    # Stock
    # ------------------------------------------------------------------

    @api.model
    def _connector_job_mag_export_stock(self, job):
        """ Send the stock of the linked products: those whose stock moved since the last time, or all
        of them when asked. To the stock items of Magento, or to each source of its Multi-Source
        Inventory mapped to a warehouse. """
        store = job.backend
        started = fields.Datetime.now()
        variants = self.env['om.magento.product'].search([
            ('store_id', '=', store.id), ('active', '=', True), *store._connector_stock_domain(),
            ('sku', '!=', False)])
        if store.stock_last_sync and not (job.payload or {}).get('full'):
            moved = store._connector_stock_changed(variants.product_id, store.stock_last_sync - timedelta(minutes=10))
            variants = variants.filtered(lambda v: v.product_id in moved)
        if store.stock_api == 'msi':
            sent = store._mag_send_source_items(variants)
        else:
            levels = store._mag_levels(variants, store._connector_stock_context())
            sent = sum(variant._mag_send_stock_item(quantity) for variant, quantity in levels)
        store.stock_last_sync = started
        return _("%(count)s stock level(s) sent", count=sent)

    def _mag_levels(self, variants, context):
        """ ``[(variant binding, quantity)]``: the stock of ``variants`` in the warehouse or location of
        ``context``, as the store counts it. """
        self.ensure_one()
        levels = self._connector_stock_quantities(variants.product_id, context)
        return [(variant, max(int(levels[variant.product_id.id]), 0)) for variant in variants]

    def _mag_stock_sources(self):
        """ ``[(source code, stock context)]``: the sources of the Multi-Source Inventory that get the
        stock, with the warehouse or location of each; the source of the store and its warehouse when
        no source is mapped. """
        self.ensure_one()
        sources = self.source_ids.filtered(lambda s: s.export_stock and (s.location_id or s.warehouse_id))
        if not sources:
            return [((self.msi_source_code or 'default').strip(), self._connector_stock_context())]
        return [(source.code, self._connector_stock_context(source.warehouse_id, source.location_id))
                for source in sources]

    def _mag_send_source_items(self, variants, chunk=100):
        """ The quantities of each source of the Multi-Source Inventory, by batches. """
        self.ensure_one()
        items = []
        for code, context in self._mag_stock_sources():
            items += [{'sku': variant.sku, 'source_code': code, 'quantity': quantity,
                       'status': 1 if quantity > 0 else 0}
                      for variant, quantity in self._mag_levels(variants, context)]
        for start in range(0, len(items), chunk):
            self._mag_post('inventory/source-items', {'sourceItems': items[start:start + chunk]})
        return len(items)

    def action_mag_import_sources(self):
        """ The sources of the Multi-Source Inventory of Magento. """
        self._mag_ensure_connected()
        Source = self.env['om.magento.source']
        for store in self:
            for source in store._mag_search('inventory/sources'):
                Source._mag_sync(store, source)
        return self._mag_notification(_("The inventory sources are up to date."))

    def action_mag_import_stock(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_import_stock', name=_("Import the stock"))
        return self._mag_notification(_("The stock is being imported: follow it in Jobs."), kind='info')

    @api.model
    def _connector_job_mag_import_stock(self, job):
        """ Count the stock of Magento in Odoo: the stock items in the warehouse of the store, or the
        quantity of each mapped source in its location. Applied when the store says so. """
        store = job.backend
        variants = self.env['om.magento.product'].search([
            ('store_id', '=', store.id), ('active', '=', True), ('product_id.is_storable', '=', True),
            ('sku', '!=', False)])
        by_sku = {v.sku: v for v in variants if v.product_id.tracking in (False, 'none')}
        counts = []  # (variant, location, quantity)
        if store.stock_api == 'msi':
            for code, context in store._mag_stock_sources():
                location = self.env['stock.location'].browse(context['location']) if context.get('location') \
                    else self.env['stock.warehouse'].browse(context['warehouse_id']).lot_stock_id
                skus = list(by_sku)
                for start in range(0, len(skus), 100):
                    chunk = ','.join(skus[start:start + 100])
                    for item in store._mag_search('inventory/source-items', [
                            ('source_code', code, 'eq'), ('sku', chunk, 'in')]):
                        if item.get('sku') in by_sku:
                            counts.append((by_sku[item['sku']], location, item.get('quantity') or 0))
        else:
            location = store.warehouse_id.lot_stock_id
            for sku, variant in by_sku.items():
                item = store._mag_get(f'stockItems/{quote_sku(sku)}') or {}
                if item.get('manage_stock', True) is not False and item.get('qty') is not None:
                    counts.append((variant, location, item['qty']))
        quants = store._connector_set_inventory([(variant.product_id, location, quantity)
                                                 for variant, location, quantity in counts],
                                                apply=store.stock_import_apply)
        return _("%(count)s quantity(ies) imported", count=len(quants))

    # ------------------------------------------------------------------
    # Prices per website
    # ------------------------------------------------------------------

    def action_mag_export_prices(self):
        self._mag_ensure_connected()
        for store in self:
            store._connector_enqueue_once('_connector_job_mag_export_prices', name=_("Send the prices"))
        return self._mag_notification(_("The prices are being sent: follow it in Jobs."), kind='info')

    @api.model
    def _cron_mag_export_prices(self):
        self._mag_connected()._mag_schedule_prices()

    def _mag_price_rows(self, variants):
        """ ``[{sku, price, store_id}]``: the price of each variant in each website with a price list;
        the base price (store 0) from the price list of the store, else the sales price. """
        self.ensure_one()
        rows = []
        for variant in variants:
            product = variant.product_id
            base = self.price_pricelist_id._get_product_price(product, 1.0) if self.price_pricelist_id \
                else product.lst_price
            rows.append({'sku': variant.sku, 'price': round(base, 4), 'store_id': 0})
            for website in self.website_ids.filtered('pricelist_id'):
                view = website.storeview_ids[:1]
                if view:
                    rows.append({'sku': variant.sku, 'store_id': int(view.external_id),
                                 'price': round(website.pricelist_id._get_product_price(product, 1.0), 4)})
        return rows

    @api.model
    def _connector_job_mag_export_prices(self, job):
        """ Send the prices of the linked simple products and variants, by batches
        (``products/base-prices``). A price per website needs the price scope Website in Magento. """
        store = job.backend
        variants = self.env['om.magento.product'].search([('store_id', '=', store.id), ('active', '=', True),
                                                          ('sku', '!=', False)])
        rows = store._mag_price_rows(variants)
        for start in range(0, len(rows), 100):
            store._mag_post('products/base-prices', {'prices': rows[start:start + 100]})
        store.price_last_sync = fields.Datetime.now()
        return _("%(count)s price(s) sent", count=len(rows))

    # ------------------------------------------------------------------
    # Webhooks (Adobe Commerce webhooks, or an extension posting JSON)
    # ------------------------------------------------------------------

    def _mag_webhook_check(self, body, signature=None, token=None):
        """ Whether a webhook comes from the store: an HMAC-SHA256 of the body with the secret of the
        store (base64 or hex), or the secret itself in a header (the custom headers of Adobe Commerce
        webhooks). """
        self.ensure_one()
        secret = self.sudo().webhook_secret
        if not secret:
            return False
        if signature:
            return verify_hmac_sha256(secret, body, signature) or \
                verify_hmac_sha256(secret, body, signature, encoding='hex')
        return bool(token) and hmac.compare_digest(secret, token.strip())

    @api.model
    def _mag_webhook_entity(self, payload, topic=''):
        """ ``(kind, key)`` of a webhook: ``order`` and its entity ID, ``product`` and its SKU, or
        ``customer`` and its ID; ``(None, None)`` when it names none of them. An invoice, shipment or
        credit memo of an order names its order. """
        topic = (topic or payload.get('topic') or payload.get('eventName') or payload.get('event') or '').lower()
        data = payload.get('data') if isinstance(payload.get('data'), dict) else payload
        for name in ('creditmemo', 'invoice', 'shipment'):
            record = data.get(name) if isinstance(data.get(name), dict) else (data if name in topic else None)
            if record and record.get('order_id'):
                return 'order', record['order_id']
        for kind, key, words in (('order', 'entity_id', ('order',)), ('product', 'sku', ('product',)),
                                 ('customer', 'id', ('customer',))):
            record = data.get(kind) if isinstance(data.get(kind), dict) else (
                data if any(w in topic for w in words) else None)
            if record and record.get(key):
                return kind, record[key]
        return None, None

    def _mag_receive_webhook(self, payload, topic=''):
        """ Queue the job of a webhook: the same job as the polling makes, so a change seen by both runs
        once. Gives the job, or None when the webhook names nothing Odoo imports. """
        self.ensure_one()
        if self.setup_pending:
            return None
        kind, key = self._mag_webhook_entity(payload, topic)
        if kind == 'order':
            return self._connector_enqueue('_connector_job_mag_import_order', {'id': int(key)}, model_name='sale.order',
                                           name=_("Webhook: order %(id)s", id=key), dedupe_key=f'order:{key}',
                                           priority=5)
        if kind == 'product':
            return self._connector_enqueue('_connector_job_mag_import_product', {'sku': str(key)},
                                           model_name='om.magento.product.template', priority=15,
                                           name=_("Webhook: product %(sku)s", sku=key), dedupe_key=f'sku:{key}')
        if kind == 'customer':
            return self._connector_enqueue('_connector_job_mag_import_customer', {'id': int(key)},
                                           model_name='om.magento.customer', priority=25,
                                           name=_("Webhook: customer %(id)s", id=key), dedupe_key=f'customer:{key}')
        _logger.info("Magento %s: webhook %s ignored, nothing Odoo imports", self.base_url, topic)
        return None

    def action_mag_new_webhook_secret(self):
        self.check_access('write')
        for store in self:
            store.sudo().webhook_secret = secrets.token_urlsafe(32)
        return True

    def _connector_job_failed(self, job):
        """ An activity for the responsible of the store, once while a failure is not looked at. """
        self.ensure_one()
        self._connector_activity(_("Magento jobs failed"),
                                 _("%(job)s failed: %(error)s", job=job.name, error=(job.error or '')[:300]))

    @api.model
    def _connector_job_kinds(self):
        return {
            '_connector_job_mag_fetch_orders': 'order',
            '_connector_job_mag_import_order': 'order',
            '_connector_job_mag_cancel': 'order',
            '_connector_job_mag_ship': 'order',
            '_connector_job_mag_invoice': 'order',
            '_connector_job_mag_refund': 'refund',
            '_connector_job_mag_fetch_products': 'product',
            '_connector_job_mag_import_product': 'product',
            '_connector_job_mag_export_product': 'product',
            '_connector_job_mag_export_prices': 'product',
            '_connector_job_mag_import_categories': 'product',
            '_connector_job_mag_export_stock': 'stock',
            '_connector_job_mag_import_stock': 'stock',
            '_connector_job_mag_fetch_customers': 'customer',
            '_connector_job_mag_import_customer': 'customer',
        }

    def _connector_job_problem(self, job, error, exception=None):
        return self._connector_problem_by_words(error) or super()._connector_job_problem(job, error, exception)

    def _connector_problem_action(self, job):
        """ An unknown or unmapped product: the products of the store. """
        self.ensure_one()
        if job.problem != 'product':
            return super()._connector_problem_action(job)
        action = self.env['ir.actions.act_window']._for_xml_id('om_magento.om_magento_product_template_action')
        action['domain'] = [('store_id', '=', self.id)]
        return action

    # ------------------------------------------------------------------
    # Operations run by hand (Run an Operation)
    # ------------------------------------------------------------------

    def action_mag_run_operation(self):
        """ The Run an Operation wizard, on this store. """
        self.ensure_one()
        return self.env['om.connector.operation.wizard'].with_context(
            active_model=self._name, active_id=self.id)._action_open(self._name)

    def _connector_operations(self):
        users, managers = 'om_magento.group_om_magento_user', 'om_magento.group_om_magento_manager'
        return [
            {'key': 'test_connection', 'label': _("Test Connection"), 'run_now': True, 'groups': managers,
             'help': _("Checks at once that Magento accepts the token of the store, and the API resources Odoo "
                       "reads. Changes nothing.")},
            {'key': 'import_orders', 'label': _("Import Orders"), 'supports_range': True, 'groups': users,
             'help': _("Imports the orders changed since the last import; with dates, the orders of the range. "
                       "Only the orders in a status to import, or imported before.")},
            {'key': 'import_customers', 'label': _("Import Customers"), 'supports_range': True, 'groups': users,
             'help': _("Imports the customers changed since the last import; with dates, the customers of the "
                       "range.")},
            {'key': 'import_products', 'label': _("Import Products"), 'supports_range': True, 'groups': users,
             'help': _("Imports the whole catalogue; with dates, the products of the range.")},
            {'key': 'import_categories', 'label': _("Import Categories"), 'groups': users,
             'help': _("Imports the categories of Magento as product categories.")},
            {'key': 'import_stock', 'label': _("Import Stock"), 'groups': users,
             'help': _("Counts the stock of Magento in the warehouse of the store, or of each mapped source.")},
            {'key': 'export_stock', 'label': _("Send Stock"), 'groups': users,
             'help': _("Sends the stock of all the linked products.")},
            {'key': 'export_prices', 'label': _("Send Prices"), 'groups': users,
             'help': _("Sends the prices of the linked products, per website when it has a price list.")},
            {'key': 'import_websites', 'label': _("Import Websites"), 'run_now': True, 'groups': users,
             'help': _("Reads the websites and store views of Magento at once, with their currency.")},
            {'key': 'link_records', 'label': _("Link Existing Records"), 'opens': True, 'groups': managers,
             'help': _("Opens Link Existing Records: links the customers, orders, invoices and credit memos already "
                       "in Odoo to those of Magento, after a dry run.")},
        ]

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        """ The operations of ``_connector_operations``, through the jobs of the buttons of the
        store. A range queues one import job per record of the range, and moves no cursor
        (``order_cursor``, ``order_last_sync``, ``product_cursor``, ``product_last_sync``,
        ``customer_cursor``, ``customer_last_sync``). """
        self.ensure_one()
        if key == 'test_connection':
            return self._mag_test_connection()
        self._mag_ensure_connected()
        if key == 'link_records':
            return self.action_connector_link_records()
        if key == 'import_websites':
            count = self._mag_import_websites()
            return {'success': True, 'message': _("Websites and store views are up to date: %(websites)s website(s), "
                                                  "%(views)s store view(s).", websites=count,
                                                  views=len(self.storeview_ids))}
        if (date_from or date_to) and key in ('import_orders', 'import_customers', 'import_products'):
            queue = {'import_orders': self._mag_queue_orders_range,
                     'import_customers': self._mag_queue_customers_range,
                     'import_products': self._mag_queue_products_range}[key]
            return self.env['om.connector.job'].union(queue(date_from, date_to, by))
        if key == 'import_orders':
            return self._connector_enqueue_once('_connector_job_mag_fetch_orders', name=_("Look for changed orders"))
        if key == 'import_customers':
            return self._connector_enqueue_once('_connector_job_mag_fetch_customers', {'full': True},
                                                name=_("Import all customers"))
        if key == 'import_products':
            return self._connector_enqueue_once('_connector_job_mag_fetch_products', {'full': True},
                                                name=_("Import all products"))
        if key == 'import_categories':
            return self._connector_enqueue_once('_connector_job_mag_import_categories',
                                                model_name='om.magento.category', name=_("Import the categories"))
        if key == 'import_stock':
            return self._connector_enqueue_once('_connector_job_mag_import_stock', name=_("Import the stock"))
        if key == 'export_stock':
            return self._connector_enqueue_once('_connector_job_mag_export_stock', {'full': True},
                                                name=_("Send all the stock"))
        if key == 'export_prices':
            return self._connector_enqueue_once('_connector_job_mag_export_prices', name=_("Send the prices"))
        return super()._connector_run_operation(key, date_from=date_from, date_to=date_to, by=by)

    def _mag_range_filters(self, date_from, date_to, by):
        """ The searchCriteria filters of a range, on the date of creation or of change (UTC, both
        included), and the field to sort on. """
        field = 'created_at' if by == 'created' else 'updated_at'
        filters = []
        if date_from:
            filters.append((field, self._mag_date(date_from), 'gteq'))
        if date_to:
            filters.append((field, self._mag_date(date_to), 'lteq'))
        return filters, (field, 'ASC')

    def _mag_queue_orders_range(self, date_from, date_to, by):
        """ One import job per order of the range in a status to import, or imported before (of the
        website of the store); the same jobs as the scheduled import. """
        self.ensure_one()
        filters, sort = self._mag_range_filters(date_from, date_to, by)
        if views := self._mag_storeview_ids():
            filters.append(('store_id', ','.join(map(str, views)), 'in'))
        statuses = set(self.order_status_ids.mapped('code'))
        known = set(self.env['sale.order'].search([('mag_store_id', '=', self.id)]).mapped('mag_order_id'))
        jobs = []
        for order in self._mag_search('orders', filters, sort=sort,
                                      fields='entity_id,increment_id,state,status,created_at,updated_at'):
            if str(order['entity_id']) not in known and order.get('status') not in statuses:
                continue
            jobs.append(self._connector_enqueue(
                '_connector_job_mag_import_order', {'id': order['entity_id'], 'updated_at': order.get('updated_at')},
                model_name='sale.order', name=_("Order %(number)s", number=order.get('increment_id') or order['entity_id']),
                dedupe_key=f"order:{order['entity_id']}"))
        return jobs

    def _mag_queue_products_range(self, date_from, date_to, by):
        self.ensure_one()
        filters, sort = self._mag_range_filters(date_from, date_to, by)
        return [self._connector_enqueue(
            '_connector_job_mag_import_product', {'sku': product['sku'], 'updated_at': product.get('updated_at')},
            model_name='om.magento.product.template', name=_("Product %(name)s", name=product.get('name') or product['sku']),
            dedupe_key=f"product:{product['id']}", priority=19 if product.get('type_id') == 'configurable' else 20)
            for product in self._mag_search('products', filters, sort=sort, fields='id,sku,name,type_id,updated_at')]

    def _mag_queue_customers_range(self, date_from, date_to, by):
        self.ensure_one()
        filters, sort = self._mag_range_filters(date_from, date_to, by)
        if self.website_id:
            filters.append(('website_id', self.website_id.external_id, 'eq'))
        return [self._connector_enqueue(
            '_connector_job_mag_import_customer', {'id': customer['id'], 'data': customer},
            model_name='om.magento.customer', name=_("Customer %(email)s", email=customer.get('email') or customer['id']),
            dedupe_key=f"customer:{customer['id']}", priority=30)
            for customer in self._mag_search('customers/search', filters, sort=sort)]

    def _mag_test_connection(self):
        """ ``{'success', 'message'}``: the address and the token of the store, and the API resources
        Odoo reads, with the words of the guided connection. Writes nothing on the store. """
        self.ensure_one()
        store = self.sudo()
        helper = self.env['om.magento.setup.wizard']
        state, message = helper._mag_check_store(store.base_url, store.store_code)
        site = helper._check_html(state, message)
        if state == 'fail':
            return {'success': False, 'message': site}
        try:
            client = MagentoClient(store.base_url, store.store_code, self._mag_token)
            client.token_getter(False)
        except UserError as e:
            return {'success': False, 'message': site + helper._check_html('fail', str(e))}
        success, html = helper._mag_check_token(client, store.auth_method, store.stock_api)
        return {'success': success, 'message': site + html}

    # ------------------------------------------------------------------
    # Link existing records (wizard of om_connector_base)
    # ------------------------------------------------------------------

    def _connector_link_kinds(self):
        return ['customer', 'order', 'invoice', 'refund']

    def _mag_link_fetch(self, path, fields, date_from=None, date_to=None, limit=None, filters=()):
        """ ``(items, total)``: the items of ``path`` created in the period, the oldest first, at most
        ``limit``; page after page, only the fields needed. """
        self.ensure_one()
        filters = list(filters)
        if date_from:
            filters.append(('created_at', self._mag_date(date_from), 'gteq'))
        if date_to:
            filters.append(('created_at', self._mag_date(date_to), 'lteq'))
        page_size = self.env.context.get('om_magento_page_size') or 100
        client = self._mag_client()
        items, total, page = [], None, 1
        while True:
            body = client.get(path, search_params(filters, page, page_size, ('created_at', 'ASC'),
                                                  f'items[{fields}],total_count')) or {}
            batch = body.get('items') or []
            total = body.get('total_count') or 0
            items += batch
            if limit and len(items) >= limit:
                return items[:limit], total
            if not batch or page >= math.ceil(total / page_size):
                return items, total
            page += 1

    def _connector_link_candidates(self, kind, memo, date_from=None, date_to=None, limit=None):
        self.ensure_one()
        method = getattr(self, f'_mag_link_{kind}s')
        return method(memo, date_from, date_to, limit)

    def _mag_link_customers(self, memo, date_from, date_to, limit):
        """ The Magento customers and their contacts: by the reference of the customer (prefix + ID,
        when the store has a prefix), else by email (a company or a person without a parent). """
        filters = [('website_id', self.website_id.external_id, 'eq')] if self.website_id else []
        customers, total = self._mag_link_fetch('customers/search', 'id,email,firstname,lastname,created_at',
                                                date_from, date_to, limit, filters)
        Binding = self.env['om.magento.customer'].with_context(active_test=False)
        bindings = Binding.search([('store_id', '=', self.id)])
        partner_of = {b.external_id: b.partner_id for b in bindings}
        customers_of = {}
        for binding in bindings:
            customers_of.setdefault(binding.partner_id.id, []).append(binding.external_id)
        Partner = self.env['res.partner'].with_context(active_test=False)
        company = [('company_id', 'in', [False, self.company_id.id])]
        refs = {str(c['id']): self._connector_customer_ref(c['id']) for c in customers}
        by_ref = {}
        if any(refs.values()):
            for partner in Partner.search([('ref', 'in', [r for r in refs.values() if r])] + company):
                by_ref.setdefault(partner.ref, Partner)
                by_ref[partner.ref] |= partner
        emails = {(c.get('email') or '').strip().lower() for c in customers} - {''}
        by_email = {}
        if emails:
            for partner in Partner.search([('email_normalized', 'in', list(emails)), ('parent_id', '=', False)]
                                          + company):
                by_email.setdefault(partner.email_normalized, Partner)
                by_email[partner.email_normalized] |= partner
        items = []
        for customer in customers:
            mag_id = str(customer['id'])
            email = (customer.get('email') or '').strip().lower()
            label = ' '.join(filter(None, [customer.get('firstname'), customer.get('lastname')]))
            label = f"{label} <{email}>" if label and email else (label or email or mag_id)
            item = {'external_id': mag_id, 'label': label}
            if mag_id in partner_of:
                item.update(already=True, records=partner_of[mag_id], reason=_("linked"))
            elif refs[mag_id] and by_ref.get(refs[mag_id]):
                item.update(records=by_ref[refs[mag_id]], reason=_("reference %(ref)s", ref=refs[mag_id]))
            elif email and by_email.get(email):
                item.update(records=by_email[email], reason=_("email %(email)s", email=email))
            else:
                item.update(records=Partner, reason=_("no contact with this reference or email"))
            records = item['records']
            if not item.get('already') and len(records) == 1 and customers_of.get(records.id):
                item.update(conflict=True, reason=_("%(contact)s is already linked to the Magento customer %(other)s",
                                                    contact=records.display_name,
                                                    other=', '.join(customers_of[records.id])))
            items.append(item)
        return items, total

    def _mag_order_keys(self, number):
        """ The names and references a sale order of the Magento order ``number`` may have. """
        keys = {number, f'#{number}'}
        if self.order_prefix:
            keys |= {f'{self.order_prefix}{number}', f'#{self.order_prefix}{number}'}
        return keys

    def _mag_link_orders(self, memo, date_from, date_to, limit):
        """ The Magento orders and the sale orders of the company named or referenced by their number
        (with the prefix of the store, with or without #): name, customer reference or source. """
        orders, total = self._mag_link_fetch('orders', 'entity_id,increment_id,created_at,grand_total',
                                             date_from, date_to, limit)
        SaleOrder = self.env['sale.order'].with_context(active_test=False)
        linked = {o.mag_order_id: o for o in SaleOrder.search([
            ('mag_store_id', '=', self.id), ('mag_order_id', 'in', [str(o['entity_id']) for o in orders])])}
        keys = set()
        for order in orders:
            keys |= self._mag_order_keys(str(order.get('increment_id') or order['entity_id']))
        found = {}
        if keys:
            keys = list(keys)
            for sale in SaleOrder.search([('company_id', '=', self.company_id.id), '|', '|',
                                          ('name', 'in', keys), ('client_order_ref', 'in', keys),
                                          ('origin', 'in', keys)]):
                for field in ('name', 'client_order_ref', 'origin'):
                    if sale[field]:
                        found.setdefault(sale[field], []).append((sale, field))
        labels = {'name': _("order name"), 'client_order_ref': _("customer reference"), 'origin': _("source")}
        items = []
        for order in orders:
            mag_id = str(order['entity_id'])
            number = str(order.get('increment_id') or mag_id)
            item = {'external_id': mag_id, 'label': f'#{number}', 'values': {'number': number}}
            if mag_id in linked:
                item.update(already=True, records=linked[mag_id], reason=_("linked"))
                items.append(item)
                continue
            records, reasons = SaleOrder, []
            for key in sorted(self._mag_order_keys(number)):
                for sale, field in found.get(key, []):
                    if sale not in records:
                        records |= sale
                    reasons.append(f'{labels[field]} {key}')
            item.update(records=records, reason=', '.join(dict.fromkeys(reasons)) or _(
                "no sale order named or referenced %(number)s", number=number))
            if len(records) == 1 and records.mag_order_id:
                item.update(conflict=True, reason=_("%(order)s is already the Magento order %(other)s",
                                                    order=records.name, other=records.mag_order_number
                                                    or records.mag_order_id))
            items.append(item)
        return items, total

    def _mag_linked_order(self, memo, mag_order_id):
        """ The sale order of the Magento order ``mag_order_id``: linked, or to link in this run. """
        mag_order_id = str(mag_order_id or '')
        return (memo.get('order') or {}).get(mag_order_id) or self.env['sale.order'].search(
            [('mag_store_id', '=', self.id), ('mag_order_id', '=', mag_order_id)], limit=1) if mag_order_id \
            else self.env['sale.order']

    def _mag_link_moves(self, memo, date_from, date_to, limit, path, move_type, field):
        """ The Magento invoices or credit memos and the invoices or credit notes of their sale order:
        by the Magento number (reference, number or payment reference of the entry), else by the
        total among the entries of the order not linked yet. """
        records, total = self._mag_link_fetch(path, 'entity_id,increment_id,order_id,grand_total,created_at',
                                              date_from, date_to, limit)
        Move = self.env['account.move']
        linked = {m[field]: m for m in Move.search([('mag_store_id', '=', self.id),
                                                    (field, 'in', [str(r['entity_id']) for r in records])])}
        items = []
        for record in records:
            mag_id = str(record['entity_id'])
            number = str(record.get('increment_id') or mag_id)
            item = {'external_id': mag_id, 'label': number}
            if mag_id in linked:
                item.update(already=True, records=linked[mag_id], reason=_("linked"))
                items.append(item)
                continue
            order = self._mag_linked_order(memo, record.get('order_id'))
            if order and not order.mag_order_id:
                # an order to link in this run: the entry is linked with it only
                item['values'] = {'depends_on': ['order', str(record.get('order_id'))]}
            if move_type == 'out_refund' and order and mag_id in (order.mag_creditmemo_ids or '').split():
                item.update(already=True, records=order, reason=_("applied to the order"))
                items.append(item)
                continue
            if not order:
                item.update(records=Move, reason=_("its Magento order %(id)s is not linked", id=record.get('order_id')))
                items.append(item)
                continue
            moves = order.invoice_ids.filtered(lambda m: m.move_type == move_type and m.state != 'cancel'
                                               and not m[field])
            keys = {number, f'#{number}'}
            by_number = moves.filtered(lambda m: keys & {m.ref, m.name, m.payment_reference})
            if by_number:
                item.update(records=by_number, reason=_("number %(number)s in %(order)s", number=number,
                                                        order=order.name))
            else:
                amount = abs(float(record.get('grand_total') or 0.0))
                by_total = moves.filtered(lambda m: m.currency_id.compare_amounts(m.amount_total, amount) == 0)
                item.update(records=by_total, reason=_("total %(amount)s in %(order)s", amount=amount, order=order.name)
                            if by_total else _("no entry of %(order)s with this number or total", order=order.name))
            items.append(item)
        return items, total

    def _mag_link_invoices(self, memo, date_from, date_to, limit):
        return self._mag_link_moves(memo, date_from, date_to, limit, 'invoices', 'out_invoice', 'mag_invoice_id')

    def _mag_link_refunds(self, memo, date_from, date_to, limit):
        return self._mag_link_moves(memo, date_from, date_to, limit, 'creditmemos', 'out_refund',
                                    'mag_creditmemo_id')

    def _connector_link_bind(self, kind, external_id, record, values):
        """ The links of the Magento connector, and nothing else: the customer binding, the Magento ID
        of the sale order, the Magento invoice or credit memo of the entry. """
        self.ensure_one()
        external_id = str(external_id)
        if kind == 'customer':
            Binding = self.env['om.magento.customer'].with_context(active_test=False)
            binding = Binding._connector_find(self, external_id)
            if binding:
                return binding
            return Binding.create({'store_id': self.id, 'external_id': external_id, 'partner_id': record.id,
                                   'sync_date': fields.Datetime.now()})
        if kind == 'order':
            if record.mag_order_id:
                if record.mag_store_id == self and record.mag_order_id == external_id:
                    return record
                raise UserError(_("%(order)s is already linked to a Magento order.", order=record.name))
            if self.env['sale.order'].search_count([('mag_store_id', '=', self.id),
                                                     ('mag_order_id', '=', external_id)]):
                raise UserError(_("The Magento order %(id)s is already linked.", id=external_id))
            record.write({'mag_store_id': self.id, 'mag_order_id': external_id,
                          'mag_order_number': (values or {}).get('number') or external_id})
            return record
        field = {'invoice': 'mag_invoice_id', 'refund': 'mag_creditmemo_id'}.get(kind)
        if not field:
            return super()._connector_link_bind(kind, external_id, record, values)
        if record[field]:
            if record[field] == external_id and record.mag_store_id == self:
                return record
            raise UserError(_("%(move)s is already linked to Magento.", move=record.name))
        if self.env['account.move'].search_count([('mag_store_id', '=', self.id), (field, '=', external_id)]):
            raise UserError(_("This Magento record is already linked."))
        record.write({'mag_store_id': self.id, field: external_id})
        return record

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    def action_open_products(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Products of %(store)s", store=self.name),
            'res_model': 'om.magento.product.template',
            'view_mode': 'list,form',
            'domain': [('store_id', '=', self.id)],
        }

    def action_open_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_magento.om_magento_sale_order_action')
        action['domain'] = [('mag_store_id', '=', self.id)]
        return action

    def action_open_admin(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.base_url, 'target': 'new'}
