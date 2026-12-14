from odoo import api, fields, models

OM_UI_SWATCHES = {
    'red': '#b42318',
    'orange': '#c2560c',
    'green': '#15803d',
    'teal': '#0b7a75',
    'blue': '#1d4ed8',
    'violet': '#6a45d8',
    'pink': '#be185d',
    'graphite': '#334155',
}


class PosConfig(models.Model):
    _inherit = 'pos.config'

    om_ui_style = fields.Selection(
        [
            ('touch', 'Touch & Scan'),
            ('dashboard', 'Retail Dashboard'),
            ('clean', 'Clean Retail'),
            ('elegant', 'Dark Elegant'),
            ('bigtouch', 'Big Touch'),
            ('restaurant', 'Restaurant'),
            ('modern', 'Modern'),
            ('stock', 'Odoo standard'),
        ],
        string='POS Look', default='touch', required=True,
        help='Touch & Scan: large touch targets, a scan-ready bar and clear scan feedback. '
             'Retail Dashboard: category sidebar with icons, welcome banner, cart with totals and a status bar. '
             'Clean Retail: narrow icon sidebar and an action bar under the screen. '
             'Dark Elegant: Clean Retail in dark colours. '
             'Big Touch: big coloured category tiles and big product cards. '
             'Restaurant: table rail of the floor next to the products (Restaurant point of sale only; '
             'other points of sale show the Retail Dashboard). '
             'Modern: the Odoo Mates POS UI in the Odoo colours. '
             'Odoo standard: the stock Point of Sale screens, untouched.')
    om_ui_color_mode = fields.Selection(
        [('light', 'Light'), ('dark', 'Dark'), ('auto', 'Follow the device')],
        string='Color Mode', default='light', required=True)
    om_ui_density = fields.Selection(
        [('comfortable', 'Comfortable'), ('compact', 'Compact')],
        string='Density', default='comfortable', required=True,
        help='Compact shows smaller product cards, so more products fit on the screen.')
    om_ui_category_position = fields.Selection(
        [('side', 'Sidebar'), ('top', 'Top bar')],
        string='Category Position', default='side', required=True,
        help='Where the product categories are shown on desktop and tablet. Phones always use the top bar.')
    om_ui_card_price = fields.Boolean(
        string='Price on Product Cards', default=True,
        help='Show the price with the pricelist, fiscal position and tax display of the order.')
    om_ui_card_stock = fields.Boolean(
        string='Stock on Product Cards', default=True,
        help='Show the quantity on hand of storable products in the stock location of this Point of Sale. '
             'Needs Inventory; read when the session opens and lowered after each sale on the device.')
    om_ui_quick_keys = fields.Boolean(
        string='Favourites and Recent Row', default=True,
        help='A row of favourite and recently sold products above the product list.')
    om_ui_cart_controls = fields.Boolean(
        string='Quick Line Buttons', default=True,
        help='Minus, plus and remove buttons on each order line.')
    om_ui_cash_notes = fields.Boolean(
        string='Quick Cash Notes', default=True,
        help='Buttons with the exact amount and the next bank notes of the currency on the payment screen.')
    om_ui_welcome = fields.Boolean(
        string='POS Welcome Banner', default=True,
        help='Retail Dashboard, Clean Retail and Dark Elegant: a welcome banner over the products '
             'and a greeting card in the category sidebar.')
    om_ui_welcome_title = fields.Char(
        string='POS Banner Title', translate=True,
        help='Empty: "Welcome to" and the name of the point of sale.')
    om_ui_welcome_subtitle = fields.Char(
        string='POS Banner Subtitle', translate=True,
        help='Empty: "Fast. Simple. Powerful."')
    om_ui_custom_colors = fields.Boolean(
        string='POS Custom Colors',
        help='Use your own colours on the look of this point of sale. Empty colours keep the colours of the look.')
    om_ui_color_accent = fields.Char(
        string='POS Main Color',
        help='Buttons, selected items, Payment, the keypad and the active category. Lighter and darker '
             'shades and a readable text colour are derived from it.')
    om_ui_color_bg = fields.Char(
        string='POS Background Color',
        help='Background behind the products and the cart. Light colour mode only.')
    om_ui_color_bar = fields.Char(
        string='POS Bar Color',
        help='The top bar, or the side bar in Clean Retail and the table rail in Restaurant. '
             'Light colour mode only.')
    om_ui_company_logo = fields.Boolean(
        string='Company Logo Set', compute='_compute_om_ui_company_logo',
        help='True when the company has its own logo, shown in the top bar.')

    @api.depends('company_id.logo')
    def _compute_om_ui_company_logo(self):
        default_logo = self._om_logo_bytes(self.env['res.company']._get_logo())
        for config in self:
            logo = self._om_logo_bytes(config.company_id.logo)
            config.om_ui_company_logo = bool(logo) and logo != default_logo

    @staticmethod
    def _om_logo_bytes(value):
        if not value:
            return b''
        content = getattr(value, 'content', None)
        return content if isinstance(content, bytes) else bytes(value)


    def action_om_ui_reset_colors(self):
        """Back to the colours of the look: the custom colours are emptied."""
        self.ensure_one()
        self.write({'om_ui_color_accent': False, 'om_ui_color_bg': False, 'om_ui_color_bar': False})

    def action_om_ui_swatch(self):
        """Main colour from one of the ready swatches (context key om_swatch)."""
        self.ensure_one()
        color = OM_UI_SWATCHES.get(self.env.context.get('om_swatch'))
        if color:
            self.write({'om_ui_custom_colors': True, 'om_ui_color_accent': color})
