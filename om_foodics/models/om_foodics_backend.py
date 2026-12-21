import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.om_connector_base.tools import crypto

from ..tools import CONSOLE_URLS, FoodicsClient

_logger = logging.getLogger(__name__)

OAUTH_ROUTE = '/om_foodics/oauth'
# what a user may still change on an account switched to Odoo (its data is kept read only)
SWITCHED_WRITABLE = {'name', 'active', 'responsible_id', 'color', 'sequence', 'message_main_attachment_id'}
SERVICE_PRODUCTS = {
    'charge': ('FOODICS-CHARGE', "Foodics Charge"),
    'rounding': ('FOODICS-ROUNDING', "Foodics Rounding"),
    'tip': ('FOODICS-TIP', "Foodics Tip"),
    'adjustment': ('FOODICS-ADJUSTMENT', "Foodics Adjustment"),
    'unknown': ('FOODICS-UNKNOWN', "Foodics Unknown Item"),
    'combo': ('FOODICS-COMBO', "Foodics Combo"),
}


class OmFoodicsBackend(models.Model):
    """ A Foodics business connected to Odoo. Its sales come into Odoo Point of Sale (connector), or
    everything Odoo needs to continue without Foodics comes in once (switch). """
    _name = 'om.foodics.backend'
    _description = 'Foodics Account'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'om.connector.backend.mixin']
    _order = 'sequence, name'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    responsible_id = fields.Many2one('res.users', domain="[('share', '=', False)]",
                                     help="Gets an activity when a job fails.")
    mode = fields.Selection([
        ('connector', 'Connector: keep selling on Foodics'),
        ('switch', 'Switch: move from Foodics to Odoo'),
        ('switched', 'Switched to Odoo'),
    ], default='connector', required=True, tracking=True,
        help="Connector: the sales of every day come from Foodics into Odoo Point of Sale.\n"
             "Switch: the menu, customers, balances and history come once, then the last sales on the cutover "
             "day; then the account is switched.\n"
             "Switched: the connection is closed, nothing more is imported; the data stays in Odoo.")
    state = fields.Selection([
        ('draft', 'Not Connected'),
        ('connected', 'Connected'),
        ('error', 'Error'),
    ], default='draft', required=True, readonly=True, tracking=True, copy=False)
    last_error = fields.Text(readonly=True, copy=False)
    # declared here so that its relation table belongs to this app, and goes with it when it is uninstalled
    partner_category_ids = fields.Many2many()

    # Connection
    environment = fields.Selection([('live', 'Live'), ('sandbox', 'Sandbox')], default='live', required=True,
                                   help="Sandbox: a test business of a Foodics developer account.")
    access_token = fields.Char(groups='om_connector_base.group_om_connector_manager', copy=False,
                               compute='_compute_secrets', inverse='_inverse_access_token',
                               help="The access token of the Foodics business: given by the Connect with Foodics "
                                    "button, or pasted.")
    access_token_encrypted = fields.Char(groups='base.group_system', copy=False)
    client_id = fields.Char(string='Client ID', groups='om_connector_base.group_om_connector_manager', copy=False,
                            help="The client ID of your Foodics app (Foodics gives it with the app).")
    client_secret = fields.Char(groups='om_connector_base.group_om_connector_manager', copy=False,
                                compute='_compute_secrets', inverse='_inverse_client_secret')
    client_secret_encrypted = fields.Char(groups='base.group_system', copy=False)
    oauth_state = fields.Char(groups='base.group_system', copy=False)
    redirect_url = fields.Char(string='Redirect URL', compute='_compute_redirect_url',
                               help="Give this address to Foodics as the redirect URL of your app.")
    business_name = fields.Char(readonly=True, copy=False)
    business_reference = fields.Char(readonly=True, copy=False)
    business_currency = fields.Char(readonly=True, copy=False)
    business_timezone = fields.Char(readonly=True, copy=False, help="As Foodics gives it, e.g. +03:00.")
    tax_included = fields.Boolean(string='Prices Include Taxes', readonly=True, copy=False,
                                  help="As the Foodics setting Tax Inclusive Pricing.")

    # What comes in
    branch_ids = fields.One2many('om.foodics.branch', 'backend_id', string='Branches')
    payment_method_ids = fields.One2many('om.foodics.payment.method', 'backend_id', string='Payment Methods')
    session_mode = fields.Selection([
        ('day', 'One session per branch and business day'),
        ('till', 'One session per Foodics till (cashier shift)'),
    ], string='POS Sessions', default='day', required=True,
        help="Per business day: the orders of a branch's business day go into one Odoo session, closed after the "
             "day is closed in Foodics.\nPer till: one Odoo session per Foodics till (the cash drawer a cashier "
             "opens and closes), imported after the till is closed, one after another.")
    start_date = fields.Date(string='Import Sales From', default=fields.Date.context_today,
                             help="The first business day whose sales come into Odoo.")
    product_auto_create = fields.Boolean(string='Create Missing Products', default=True,
                                         help="A Foodics product whose SKU or barcode is not in Odoo is created. "
                                              "Else it is only linked when found.")
    import_images = fields.Boolean(string='Import Images', default=True)
    master_auto_import = fields.Boolean(string='Import the Menu Every Day')
    order_auto_import = fields.Boolean(string='Import the Sales Every Day',
                                       help="The scheduled sync imports the closed business days (or tills).")
    charge_product_id = fields.Many2one('product.product', check_company=True,
                                        help="For a charge of an order not found in Foodics anymore.")
    rounding_product_id = fields.Many2one('product.product', check_company=True)
    tip_product_id = fields.Many2one('product.product', check_company=True)
    adjustment_product_id = fields.Many2one(
        'product.product', string='Adjustment Product', check_company=True,
        help="The line that keeps the total of an order equal to Foodics (cents of rounding, discounts taxed "
             "before the discount).")
    unknown_product_id = fields.Many2one('product.product', string='Unknown Item Product', check_company=True,
                                         help="For a product of an order that cannot be found nor created.")
    last_menu_import = fields.Datetime(string='Menu Imported On', readonly=True, copy=False)
    last_customer_import = fields.Datetime(string='Customers Imported On', readonly=True, copy=False)
    last_order_import = fields.Datetime(string='Sales Imported On', readonly=True, copy=False)

    branch_count = fields.Integer(compute='_compute_counts')
    product_count = fields.Integer(compute='_compute_counts')
    customer_count = fields.Integer(compute='_compute_counts')
    order_count = fields.Integer(compute='_compute_counts')
    day_count = fields.Integer(compute='_compute_counts')
    day_diff_count = fields.Integer(compute='_compute_counts')

    # ------------------------------------------------------------------
    # Fields
    # ------------------------------------------------------------------

    def _compute_secrets(self):
        for backend in self:
            sudo = backend.sudo()
            backend.access_token = crypto.decrypt(self.env, sudo.access_token_encrypted)
            backend.client_secret = crypto.decrypt(self.env, sudo.client_secret_encrypted)

    def _inverse_access_token(self):
        for backend in self:
            backend.sudo().access_token_encrypted = crypto.encrypt(self.env, (backend.access_token or '').strip())

    def _inverse_client_secret(self):
        for backend in self:
            backend.sudo().client_secret_encrypted = crypto.encrypt(self.env, (backend.client_secret or '').strip())

    def _compute_redirect_url(self):
        base_url = self.get_base_url().rstrip('/')
        for backend in self:
            backend.redirect_url = f'{base_url}{OAUTH_ROUTE}'

    def _compute_counts(self):
        def count(model):
            return {backend.id: n for backend, n in self.env[model]._read_group(
                [('backend_id', 'in', self.ids)], ['backend_id'], ['__count'])}
        branches, products = count('om.foodics.branch'), count('om.foodics.product')
        customers, orders, days = count('om.foodics.customer'), count('om.foodics.order'), count('om.foodics.day')
        diffs = {backend.id: n for backend, n in self.env['om.foodics.day']._read_group(
            [('backend_id', 'in', self.ids), ('state', '=', 'diff')], ['backend_id'], ['__count'])}
        for backend in self:
            backend.branch_count = branches.get(backend.id, 0)
            backend.product_count = products.get(backend.id, 0)
            backend.customer_count = customers.get(backend.id, 0)
            backend.order_count = orders.get(backend.id, 0)
            backend.day_count = days.get(backend.id, 0)
            backend.day_diff_count = diffs.get(backend.id, 0)

    def write(self, vals):
        if set(vals) - SWITCHED_WRITABLE and any(backend.mode == 'switched' for backend in self) \
                and not self.env.context.get('om_foodics_switching'):
            raise UserError(self.env._(
                "This Foodics account is switched to Odoo: its settings and data are kept read only."))
        return super().write(vals)

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def _fdk_client(self):
        self.ensure_one()
        return FoodicsClient(self.environment, self.sudo().access_token)

    def _fdk_check_active(self):
        """ Nothing is imported once the account is switched to Odoo. """
        for backend in self:
            if backend.mode == 'switched':
                raise UserError(self.env._(
                    "%(account)s is switched to Odoo: nothing more is imported from Foodics.",
                    account=backend.display_name))

    def action_connect(self):
        """ Test the token, read the business and its settings, its branches and payment methods. """
        self._fdk_check_active()
        for backend in self:
            try:
                client = backend._fdk_client()
                who = client.get('whoami') or {}
                settings = client.get('settings') or {}
            except UserError as error:
                backend.write({'state': 'error', 'last_error': str(error)})
                return backend._fdk_notify(str(error), 'danger')
            business = who.get('business') or {}
            backend.write({
                'state': 'connected',
                'last_error': False,
                'business_name': business.get('name'),
                'business_reference': str(business.get('reference') or '') or False,
                'business_currency': settings.get('business_currency'),
                'business_timezone': settings.get('business_timezone'),
                'tax_included': bool(settings.get('tax_inclusive_pricing')),
            })
            backend._fdk_import_branches()
            backend._fdk_import_payment_methods()
            if backend.business_currency and backend.business_currency != backend.company_id.currency_id.name:
                backend.last_error = self.env._(
                    "The currency of the Foodics business (%(foodics)s) is not the currency of %(company)s "
                    "(%(odoo)s): the amounts are taken as they are.", foodics=backend.business_currency,
                    company=backend.company_id.name, odoo=backend.company_id.currency_id.name)
        if len(self) == 1:
            return self._fdk_notify(self.env._("Connected to %(business)s.", business=self.business_name or '?'),
                                    'success')
        return True

    def _fdk_notify(self, message, kind='info'):
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': message, 'type': kind, 'sticky': kind == 'danger',
                           'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def action_oauth_start(self):
        """ Open the Foodics page where the owner of the business allows Odoo to read it. """
        self.ensure_one()
        self._fdk_check_active()
        if not self.sudo().client_id or not self.sudo().client_secret:
            raise UserError(self.env._("Set the Client ID and Client Secret of your Foodics app first, or paste an "
                                       "access token."))
        state = f'{self.id}-{secrets.token_urlsafe(24)}'
        self.sudo().oauth_state = state
        query = urlencode({'client_id': self.sudo().client_id, 'state': state})
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': f"{CONSOLE_URLS[self.environment]}/authorize?{query}"}

    def _fdk_oauth_finish(self, state, code):
        """ The OAuth flow came back with ``code``: ask Foodics for the token. """
        self.ensure_one()
        sudo = self.sudo()
        if not state or not sudo.oauth_state or not secrets.compare_digest(state, sudo.oauth_state):
            raise UserError(self.env._("The answer of Foodics does not match the request: start again."))
        token = FoodicsClient.exchange_code(self.environment, sudo.client_id, sudo.client_secret, code,
                                            self.redirect_url)
        sudo.write({'access_token': token, 'oauth_state': False})
        self.action_connect()

    # ------------------------------------------------------------------
    # Dates: Foodics gives UTC times and business dates
    # ------------------------------------------------------------------

    @api.model
    def _fdk_datetime(self, value):
        """ A Foodics time (``2026-12-10 14:02:05``, UTC) as an Odoo datetime. """
        if not value:
            return False
        try:
            return fields.Datetime.to_datetime(str(value)[:19])
        except ValueError:
            return False

    def _fdk_offset(self):
        match = re.match(r'^([+-])(\d{1,2}):?(\d{2})?$', (self.business_timezone or '').strip())
        if not match:
            return timedelta(0)
        sign = -1 if match.group(1) == '-' else 1
        return sign * timedelta(hours=int(match.group(2)), minutes=int(match.group(3) or 0))

    def _fdk_today(self):
        """ Today in the time zone of the business. """
        self.ensure_one()
        return (datetime.now(timezone.utc).replace(tzinfo=None) + self._fdk_offset()).date()

    # ------------------------------------------------------------------
    # Scheduled syncs and operations (engine of om_connector_base)
    # ------------------------------------------------------------------

    @api.model
    def _connector_syncs(self):
        return [
            {'key': 'menu', 'label': self.env._("Import the menu and customers"), 'method': '_fdk_schedule_master',
             'field': 'master_auto_import', 'interval_number': 1, 'interval_type': 'days'},
            {'key': 'orders', 'label': self.env._("Import the closed business days"),
             'method': '_fdk_schedule_orders', 'field': 'order_auto_import', 'interval_number': 1,
             'interval_type': 'days'},
        ]

    def _connector_operations(self):
        return [
            {'key': 'test', 'label': self.env._("Test the connection"), 'run_now': True,
             'help': self.env._("Reads the business, its branches and payment methods.")},
            {'key': 'menu', 'label': self.env._("Import the menu"),
             'help': self.env._("Taxes, categories, products, modifiers, combos and charges.")},
            {'key': 'customers', 'label': self.env._("Import the customers"),
             'help': self.env._("With their house account balances.")},
            {'key': 'orders', 'label': self.env._("Import the sales"), 'supports_range': True,
             'help': self.env._("The closed business days of the range (by business date), or the days not "
                                "imported yet.")},
        ]

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        self.ensure_one()
        self._fdk_check_active()
        if key == 'test':
            self.action_connect()
            return {'success': self.state == 'connected',
                    'message': self.last_error or self.env._("Connected to %(business)s.",
                                                             business=self.business_name or '?')}
        if key == 'menu':
            return self._connector_enqueue('_connector_job_import_menu', name=self.env._("Import the menu"))
        if key == 'customers':
            return self._connector_enqueue('_connector_job_import_customers',
                                           name=self.env._("Import the customers"))
        if key == 'orders':
            if date_from or date_to:
                start = (date_from or date_to).date() if hasattr(date_from or date_to, 'date') else date_from
                end = date_to.date() if hasattr(date_to, 'date') else (date_to or start)
                return self._fdk_enqueue_range(start, end)
            return self._fdk_schedule_orders()
        return super()._connector_run_operation(key, date_from=date_from, date_to=date_to, by=by)

    def _connector_job_context(self):
        return {'tz': 'UTC'}

    def action_import_menu(self):
        self._fdk_check_active()
        for backend in self:
            backend._connector_enqueue_once('_connector_job_import_menu', name=self.env._("Import the menu"))
        return self._fdk_notify(self.env._("The menu import is queued."))

    def action_import_customers(self):
        self._fdk_check_active()
        for backend in self:
            backend._connector_enqueue_once('_connector_job_import_customers',
                                            name=self.env._("Import the customers"))
        return self._fdk_notify(self.env._("The customer import is queued."))

    def action_import_sales(self):
        self._fdk_check_active()
        jobs = self.env['om.connector.job']
        for backend in self:
            jobs |= backend._fdk_schedule_orders()
        return self._fdk_notify(self.env._("%(count)s business days queued.", count=len(jobs)))

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------

    def _fdk_action(self, model, name, view_mode='list,form', context=None):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': model, 'name': name, 'view_mode': view_mode,
                'domain': [('backend_id', '=', self.id)],
                'context': {'default_backend_id': self.id, **(context or {})}}

    def action_open_branches(self):
        return self._fdk_action('om.foodics.branch', self.env._("Branches"), 'list')

    def action_open_products(self):
        return self._fdk_action('om.foodics.product', self.env._("Products"), 'list')

    def action_open_customers(self):
        return self._fdk_action('om.foodics.customer', self.env._("Customers"), 'list')

    def action_open_orders(self):
        return self._fdk_action('om.foodics.order', self.env._("Orders"), 'list')

    def action_open_days(self):
        return self._fdk_action('om.foodics.day', self.env._("Business Days"), 'list,pivot,graph')

    # ------------------------------------------------------------------
    # Products made for the order lines that are not menu items
    # ------------------------------------------------------------------

    def _fdk_service_product(self, key):
        """ The product of the lines ``key`` (charge, rounding, tip, adjustment, unknown, combo): the one set
        on the account, else found by its internal reference or created (and set). """
        self.ensure_one()
        field = f'{key}_product_id'
        product = self[field] if field in self._fields else self.env['product.product']
        if product:
            return product
        code, name = SERVICE_PRODUCTS[key]
        Product = self.env['product.product'].sudo().with_context(active_test=False)
        product = Product.search([('default_code', '=', code),
                                  ('company_id', 'in', [False, self.company_id.id])], limit=1)
        if not product:
            product = Product.create({
                'name': name, 'default_code': code, 'type': 'service', 'list_price': 0.0,
                'sale_ok': True, 'purchase_ok': False, 'available_in_pos': True, 'taxes_id': [fields.Command.clear()],
            })
        if field in self._fields:
            self.with_context(om_foodics_switching=True)[field] = product
        return product

    def _fdk_mismatch(self, kind, message, reference=None, product=None):
        self.env['om.connector.mismatch']._connector_add(self, kind, message, reference=reference, product=product)

    def _fdk_log(self, message):
        self.message_post(body=Markup('<p>%s</p>') % message)
