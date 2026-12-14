import base64
import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import file_open, is_html_empty
from odoo.tools.translate import LazyTranslate

from . import receipt_art
from .receipt_presets import TEMPLATE_COUNTRY, TEMPLATE_TAGS, TEMPLATES, template_presets

_lt = LazyTranslate(__name__)

_logger = logging.getLogger(__name__)

SECTION_CODES = [
    ('header', 'Header'),
    ('order', 'Order info'),
    ('lines', 'Lines'),
    ('totals', 'Totals'),
    ('payments', 'Payments'),
    ('footer', 'Footer'),
]
DEFAULT_SECTIONS = [code for code, _label in SECTION_CODES]

# background of the "Dark header block" decoration
DARK_HEADER_COLOR = '#1f1f1f'


def _is_dark(color):
    """True for a colour with a low relative luminance (WCAG formula), e.g. a dark header background."""
    color = (color or '').lstrip('#')
    if len(color) == 3:
        color = ''.join(c * 2 for c in color)
    try:
        channels = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    except ValueError:
        return False
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2] < 0.2

# Values of the standard Odoo receipt. A layout with these values (Classic) prints the stock receipt.
STOCK_VALUES = {
    'paper_width': '80',
    'font_family': 'sans',
    'font_size': 'normal',
    'separator': False,
    'show_logo': True,
    'logo_size': 'medium',
    'logo_align': 'center',
    'company_position': 'footer',
    'show_company_name': False,
    'show_shop_name': True,
    'show_address': True,
    'show_phone': True,
    'show_email': True,
    'show_website': True,
    'show_vat': True,
    'show_order_ref': True,
    'show_date': True,
    'show_cashier': True,
    'show_customer': True,
    'show_customer_phone': False,
    'show_customer_address': False,
    'show_table': True,
    'show_order_note': True,
    'show_unit_price': True,
    'show_line_discount': True,
    'show_internal_ref': False,
    'qty_position': 'before',
    'show_line_note': True,
    'line_indent': False,
    'show_subtotal': True,
    'tax_display': 'standard',
    'show_savings': False,
    'show_rounding': True,
    'show_payments': True,
    'show_change': True,
    'show_footer_website': False,
    'social_links': False,
    'qr_mode': 'off',
    'invoice_qr': 'stock',
    'show_powered_by': True,
    'qr_value': False,
    'qr_caption': False,
    'show_barcode': False,
    'thank_you_text': False,
    'title_text': False,
    'unit_price_format': 'standard',
    'big_total': False,
    'big_order_number': False,
    'qr_size': 'medium',
    'hide_prices': False,
    'text_direction': 'ltr',
    'thank_you_text_2': False,
    # design
    'receipt_lang': 'session',
    'receipt_lang_code': False,
    'second_lang': False,
    'brand_style': 'none',
    'brand_size': 'large',
    'brand_font': 'sans',
    'tagline': False,
    'tagline_2': False,
    'header_icon': 'none',
    'header_icon_style': 'line',
    'info_style': 'standard',
    'lines_style': 'standard',
    'amount_symbol': 'all',
    'totals_style': 'standard',
    'total_style': 'standard',
    'payment_style': 'standard',
    'accent_color': False,
    'accent_color_2': False,
    'bw_mode': False,
    'decoration': 'none',
    'frame': 'none',
    'decoration_image_position': 'footer',
    'ornament': 'none',
    'footer_icon': 'none',
    'thank_you_style': 'bold',
    'thank_you_subline': False,
    'thank_you_subline_2': False,
    'thank_you_position': 'bottom',
    'qr_layout': 'stacked',
    'show_item_count': True,
}
# translatable texts, read in the language of the receipt
TRANSLATED_TEXTS = ['title_text', 'qr_caption', 'thank_you_text', 'tagline', 'thank_you_subline']
HTML_FIELDS = ['header_text', 'footer_text', 'return_policy', 'header_text_2', 'footer_text_2', 'return_policy_2']
QR_WIDTH = {'small': 25, 'medium': 35, 'large': 55}

PAPER_WIDTH_PX = {'58': 384, '80': 512, 'a5': 560, 'a4': 760}
FONT_SCALE = {'small': 0.85, 'normal': 1.0, 'large': 1.15}
# font-size / line-height of the stock receipt classes (point_of_sale.pos_order_receipt_style)
STOCK_TEXT_SIZES = [
    ('', 22, 33),
    ('.text-small', 18, 26),
    ('.text-normal', 22, 31),
    ('.text-large', 30, 40),
    ('.text-huge', 45, 60),
    ('.text-insane', 50, 74),
]
LOGO_WIDTH = {'small': 30, 'medium': 50, 'large': 80}


# Words printed by the designed blocks, in the language of the receipt and in the second language.
LABELS = [
    ('receipt_no', _lt("Receipt No.")),
    ('date', _lt("Date")),
    ('cashier', _lt("Cashier")),
    ('table', _lt("Table")),
    ('order', _lt("Order")),
    ('store', _lt("Store")),
    ('till', _lt("Till")),
    ('trans', _lt("Trans.")),
    ('number', _lt("No.")),
    ('item', _lt("Item")),
    ('qty', _lt("Qty")),
    ('price', _lt("Price")),
    ('amount', _lt("Amount")),
    ('subtotal', _lt("Subtotal")),
    ('tax', _lt("Tax")),
    ('incl_tax', _lt("incl. tax")),
    ('total', _lt("Total")),
    ('card', _lt("Card")),
    ('tendered', _lt("Tendered")),
    ('change', _lt("Change")),
    ('rounding', _lt("Rounding")),
    ('you_saved', _lt("You saved")),
]
LABEL_CODES = [(code, term._source) for code, term in LABELS]
RTL_LANG_PREFIXES = ('ar', 'he', 'fa', 'ur', 'ps', 'yi', 'ckb', 'dv', 'ug', 'sd')
BRAND_SIZE = {'medium': 30, 'large': 40, 'xl': 52}
ICON_WIDTH = {'small': 60, 'medium': 88, 'large': 120}


def _translate_label(term, lang):
    """Translation of a label in `lang`, False when the language has none (never the English word again)."""
    if not lang:
        return False
    if lang.startswith('en_'):
        return term._source
    translated = term._translate(lang)
    return translated if translated and translated != term._source else False


def _lang_is_rtl(env, code):
    if not code:
        return False
    lang = env['res.lang'].with_context(active_test=False).search([('code', '=', code)], limit=1)
    if lang:
        return lang.direction == 'rtl'
    return code.split('_')[0] in RTL_LANG_PREFIXES

class OmPosReceiptLayout(models.Model):
    _name = 'om.pos.receipt.layout'
    _description = 'POS Receipt Layout'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', help="Leave empty to share the layout between companies.")
    template = fields.Selection(
        TEMPLATES, string='Starting Template', required=True, default='classic',
        help="Choosing a template resets the options below to its values. Classic is the standard Odoo receipt.")
    config_ids = fields.One2many('pos.config', 'om_receipt_layout_id', string='Points of Sale')

    # Page
    paper_width = fields.Selection(
        [('58', '58 mm'), ('80', '80 mm'), ('a5', 'A5 / half page'), ('a4', 'A4')],
        required=True, default='80')
    font_family = fields.Selection(
        [('sans', 'Sans serif'), ('mono', 'Monospace')], string='Font', required=True, default='sans')
    font_size = fields.Selection(
        [('small', 'Small'), ('normal', 'Normal'), ('large', 'Large')], required=True, default='normal')
    separator = fields.Boolean('Section Separators', help="Dashed lines between the sections.")
    text_direction = fields.Selection(
        [('ltr', 'Left to right'), ('rtl', 'Right to left'), ('auto', 'Language of the receipt')],
        required=True, default='ltr',
        help="Language of the receipt: right to left when the receipt is printed in Arabic, Hebrew, Persian...")
    title_text = fields.Char('Title', translate=True, help='Printed above the order reference, e.g. "TAX INVOICE".')
    hide_prices = fields.Boolean(help="Gift receipt: items and quantities only, no prices and no totals.")

    # Header
    show_logo = fields.Boolean('Logo', default=True)
    logo_size = fields.Selection(
        [('small', 'Small'), ('medium', 'Medium'), ('large', 'Large')], required=True, default='medium')
    logo_align = fields.Selection(
        [('left', 'Left'), ('center', 'Center'), ('right', 'Right')], string='Logo Alignment', required=True,
        default='center')
    company_position = fields.Selection(
        [('footer', 'Footer (standard)'), ('header', 'Header'), ('hidden', 'Hidden')], string='Company Details',
        required=True, default='footer')
    show_company_name = fields.Boolean('Company Name')
    show_shop_name = fields.Boolean('Shop Name', default=True)
    show_address = fields.Boolean('Address', default=True)
    show_phone = fields.Boolean('Phone', default=True)
    show_email = fields.Boolean('Email', default=True)
    show_website = fields.Boolean('Website', default=True)
    show_vat = fields.Boolean('Tax ID', default=True)
    header_text = fields.Html(translate=True)
    header_text_2 = fields.Html('Header Text (second language)')
    big_order_number = fields.Boolean(
        'Large Order Number', help="Order number (tracking number) in very large print, for pickup.")

    # Order info
    show_order_ref = fields.Boolean('Order Reference', default=True)
    show_date = fields.Boolean('Date and Time', default=True)
    show_cashier = fields.Boolean('Cashier', default=True)
    show_customer = fields.Boolean('Customer Name', default=True)
    show_customer_phone = fields.Boolean('Customer Phone')
    show_customer_address = fields.Boolean('Customer Address')
    show_table = fields.Boolean('Table and Guests', default=True, help="Restaurants only.")
    show_order_note = fields.Boolean('Order Note', default=True)

    # Lines
    show_unit_price = fields.Boolean('Unit Price', default=True)
    show_line_discount = fields.Boolean('Line Discount', default=True)
    show_internal_ref = fields.Boolean('Internal Reference')
    unit_price_format = fields.Selection(
        [('standard', 'Price per unit'), ('qty_x_price', 'Quantity x unit price')],
        required=True, default='standard')
    qty_position = fields.Selection(
        [('before', 'Before the name'), ('after', 'After the name')], string='Quantity', required=True,
        default='before')
    show_line_note = fields.Boolean('Line Notes', default=True)
    line_indent = fields.Boolean(
        'Indent Combos and Attributes',
        help="Attributes on their own line and combo items indented under their combo.")

    # Totals
    show_subtotal = fields.Boolean('Subtotal', default=True)
    tax_display = fields.Selection(
        [('standard', 'Standard'), ('table', 'Breakdown table'), ('total', 'Tax total only'),
         ('included', 'Included tax note'), ('hidden', 'Hidden')],
        string='Taxes', required=True, default='standard')
    show_savings = fields.Boolean('Total Savings', help='"You saved" line with the discounts of the order.')
    show_rounding = fields.Boolean('Rounding', default=True)
    big_total = fields.Boolean('Large Total')
    show_item_count = fields.Boolean('Total Items', default=True)
    show_payments = fields.Boolean('Payment Lines', default=True)
    show_change = fields.Boolean('Change', default=True)

    # Footer
    footer_text = fields.Html(translate=True)
    return_policy = fields.Html(translate=True)
    footer_text_2 = fields.Html('Footer Text (second language)')
    return_policy_2 = fields.Html('Return Policy (second language)')
    show_footer_website = fields.Boolean('Website in Footer')
    social_links = fields.Text(help="One per line, e.g. instagram.com/yourshop")
    qr_mode = fields.Selection(
        [('off', 'Off'), ('invoice', 'Invoice link of the order'), ('portal', 'Customer portal'),
         ('url', 'Custom URL'), ('text', 'Custom text')],
        string='QR Code', required=True, default='off',
        help="Invoice link: the customer opens the order page to get or download the invoice.")
    invoice_qr = fields.Selection(
        [('stock', 'Separate block'), ('merge', 'In the QR code of the design'), ('hide', 'Hidden')],
        string='Invoice QR (self-invoicing)', required=True, default='stock',
        help="Where the invoice request of self-invoicing is printed. In the QR code of the design: the QR code"
             " of the receipt becomes the invoice link, with the code under it.")
    show_powered_by = fields.Boolean("Show 'Powered by Odoo'")
    qr_value = fields.Char('QR Content')
    qr_caption = fields.Char('QR Caption', translate=True)
    qr_size = fields.Selection(
        [('small', 'Small'), ('medium', 'Medium'), ('large', 'Large')], string='QR Size', required=True,
        default='medium')
    show_barcode = fields.Boolean('Order Barcode', help="Barcode of the order reference.")
    thank_you_text = fields.Char(translate=True)
    thank_you_text_2 = fields.Char('Thank You Text (second language)')

    # Language
    receipt_lang = fields.Selection(
        [('session', 'Language of the point of sale user'), ('company', 'Language of the company'),
         ('fixed', 'Fixed language')],
        string='Receipt Language', required=True, default='session',
        help="Language of the words printed by the design (Item, Qty, Total...) and of the texts below.")
    receipt_lang_code = fields.Selection('_om_all_langs', string='Fixed Language')
    second_lang = fields.Selection(
        '_om_all_langs', string='Second Language',
        help="Prints the words of the design a second time in this language (e.g. Arabic under English). "
             "Taken from the translations, or from your own words in the Second Language tab.")
    label_ids = fields.One2many('om.pos.receipt.label', 'layout_id', string='Second Language Words', copy=True)

    # Design: brand
    brand_style = fields.Selection(
        [('none', 'None'), ('name', 'Company name as title')], string='Brand', required=True, default='none',
        help="Prints the company name in large letters in the accent colour, with the tagline under it.")
    brand_size = fields.Selection(
        [('medium', 'Medium'), ('large', 'Large'), ('xl', 'Extra large')], string='Name Size', required=True,
        default='large')
    brand_font = fields.Selection(
        [('sans', 'Sans serif'), ('serif', 'Serif'), ('spaced', 'Spaced capitals'), ('script', 'Handwriting')],
        string='Name Font', required=True, default='sans')
    tagline = fields.Char(translate=True, help='e.g. "Fresh every day"')
    tagline_2 = fields.Char('Tagline (second language)')
    header_icon = fields.Selection(
        receipt_art.ICON_CHOICES, string='Icon', required=True, default='none',
        help="Line icon above the name, printed when the logo is off or missing.")
    header_icon_style = fields.Selection(
        [('line', 'Line'), ('circle', 'White on a disc')], string='Icon Style', required=True, default='line')

    # Design: blocks
    info_style = fields.Selection(
        [('standard', 'Standard'), ('labels', 'Label : value (Receipt No., Date, Cashier)'),
         ('labels_till', 'Label : value with till (Receipt No., Date, Till and Cashier)'),
         ('restaurant', 'Table | Order, then date'), ('oneline', 'Reference and date on one line'),
         ('store_line', 'Store / Till / Trans. on one line'), ('number_date', 'Number and date with weekday')],
        string='Order Info Style', required=True, default='standard')
    lines_style = fields.Selection(
        [('standard', 'Standard'), ('table', 'Table: Item / Qty / Price / Total'),
         ('minimal', 'Two columns: item and total')],
        required=True, default='standard')
    amount_symbol = fields.Selection(
        [('all', 'On every amount'), ('totals', 'On the totals only')], string='Currency Symbol', required=True,
        default='all', help="Lines table and two columns styles.")
    totals_style = fields.Selection(
        [('standard', 'Standard'), ('designed', 'Designed (labels in the receipt languages)')],
        string='Totals Block', required=True, default='standard')
    total_style = fields.Selection(
        [('standard', 'Standard'), ('bold', 'Large and bold with a rule'), ('double', 'Double rule'),
         ('band', 'Filled band in the accent colour')], string='Total Line', required=True, default='standard')
    payment_style = fields.Selection(
        [('standard', 'Payment method names'), ('card', 'Card **** 1234 when the last digits are known'),
         ('tendered', 'Tendered amount')], string='Payment Lines Style', required=True, default='standard')

    # Design: colours and decorations
    accent_color = fields.Char('Accent Colour', help="Name, rules, total band and decorations. Empty: black.")
    accent_color_2 = fields.Char('Second Colour', help="Second colour of two-colour decorations.")
    bw_mode = fields.Boolean(
        'Black and White (thermal)',
        help="Forces pure black for thermal printers: colours and images are for the screen, email and office "
             "printers.")
    decoration = fields.Selection(
        [('none', 'None'), ('wave', 'Bottom wave'), ('swoosh', 'Corner swooshes'), ('corner', 'Corner bands'),
         ('stripes', 'Diagonal stripes'), ('dark_header', 'Dark header block'),
         ('zigzag', 'Torn edges (screen and email)'), ('flag_swoosh', 'Two-colour swoosh'),
         ('foliage', 'Leaves at the bottom'), ('domes', 'Domes skyline at the bottom')],
        required=True, default='none')
    logo_white = fields.Boolean(
        'White Logo on Dark Header', compute='_compute_logo_white', store=True, readonly=False,
        help="Prints the logo in white on a dark header, so a dark logo stays visible. Turn it off for a logo "
             "made for dark backgrounds.")
    frame = fields.Selection(
        [('none', 'None'), ('double', 'Double border'), ('arabesque', 'Arches border')],
        required=True, default='none')
    decoration_image = fields.Binary(help="Your own illustration, e.g. food doodles or a fashion drawing.")
    decoration_image_position = fields.Selection(
        [('header', 'Top'), ('footer', 'Bottom'), ('side', 'Side, behind the lines')],
        string='Image Position', required=True, default='footer')
    ornament = fields.Selection(
        [('none', 'None'), ('lines', 'Lines on both sides'), ('sprigs', 'Leaf sprigs'), ('blossom', 'Blossoms'),
         ('maple', 'Maple leaf'), ('tower', 'Tower')],
        string='Thank You Ornament', required=True, default='none')
    footer_icon = fields.Selection(receipt_art.ICON_CHOICES, required=True, default='none')
    thank_you_style = fields.Selection(
        [('bold', 'Bold'), ('script', 'Handwriting')], required=True, default='bold')
    thank_you_subline = fields.Char('Thank You Sub-line', translate=True, help='e.g. "Visit again soon"')
    thank_you_subline_2 = fields.Char('Sub-line (second language)')
    thank_you_position = fields.Selection(
        [('bottom', 'Bottom'), ('top', 'Above the QR code and barcode')], required=True, default='bottom')
    qr_layout = fields.Selection(
        [('stacked', 'Caption under the QR code'), ('side', 'Caption beside the QR code')],
        string='QR Caption Position', required=True, default='stacked')

    section_ids = fields.One2many('om.pos.receipt.section', 'layout_id', string='Section Order', copy=True)

    # Preview
    preview_order_id = fields.Many2one(
        'pos.order', string='Sample Order', domain="[('state', 'in', ('paid', 'done'))]",
        help="Order used for the preview. Empty: the last paid order of the points of sale using this layout.")
    preview_html = fields.Text('Preview', compute='_compute_preview_html')

    @api.model
    def _om_all_langs(self):
        langs = self.env['res.lang'].with_context(active_test=False).search([('active', 'in', (True, False))])
        return sorted(((lang.code, lang.name) for lang in langs), key=lambda item: item[1])

    @api.model
    def _om_option_fields(self):
        return list(STOCK_VALUES) + HTML_FIELDS + ['decoration_image']

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('section_ids'):
                vals['section_ids'] = [
                    fields.Command.create({'code': code, 'sequence': index})
                    for index, code in enumerate(DEFAULT_SECTIONS)
                ]
            if not vals.get('label_ids'):
                vals['label_ids'] = [fields.Command.create({'code': code}) for code, _label in LABEL_CODES]
        return super().create(vals_list)

    @api.onchange('template')
    def _onchange_template(self):
        presets = template_presets(self.env)
        values = dict(STOCK_VALUES, **dict.fromkeys(HTML_FIELDS, False))
        values.update(presets.get(self.template, {}))
        words = values.pop('label_words', {})
        self.update(values)
        if self.label_ids:
            for label in self.label_ids:
                label.value = words.get(label.code, False)
        else:
            self.label_ids = [fields.Command.create({'code': code, 'value': words.get(code, False)})
                              for code, _label in LABEL_CODES]

    def action_copy_label_translations(self):
        for layout in self:
            for label in layout.label_ids:
                if not label.value and label.translation:
                    label.value = label.translation

    @api.model
    def _om_drop_ready_layouts(self):
        """Upgrade step: the designs are not records any more (the gallery reads them from the code).
        Layouts created as ready layouts by earlier versions are deleted when no point of sale uses
        them; a used one stays as a normal layout of the user (without its module identifier)."""
        data = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'om_pos_receipt_designer'), ('model', '=', self._name), ('name', '=like', 'layout_%'),
            ('name', '!=', 'layout_standard'),
        ])
        layouts = self.sudo().with_context(active_test=False).browse(data.mapped('res_id')).exists()
        Config = self.env['pos.config'].sudo().with_context(active_test=False)
        used = Config.search([
            '|', ('om_receipt_layout_id', 'in', layouts.ids), ('om_gift_receipt_layout_id', 'in', layouts.ids),
        ])
        used_layouts = used.om_receipt_layout_id | used.om_gift_receipt_layout_id
        data.filtered(lambda imd: imd.res_id in used_layouts.ids).unlink()
        (layouts - used_layouts).unlink()

    def action_reset_sections(self):
        for layout in self:
            layout.section_ids = [fields.Command.clear()] + [
                fields.Command.create({'code': code, 'sequence': index}) for index, code in enumerate(DEFAULT_SECTIONS)
            ]

    def _om_sections(self):
        self.ensure_one()
        sections = self.section_ids.sorted(lambda s: (s.sequence, s.code and DEFAULT_SECTIONS.index(s.code)))
        codes = [section.code for section in sections if section.code]
        # sections missing from the list keep their standard place at the end
        codes += [code for code in DEFAULT_SECTIONS if code not in codes]
        return codes

    def _om_is_stock(self, ignore=()):
        """True when the layout prints exactly the standard Odoo receipt (options in ignore aside)."""
        self.ensure_one()
        if any((self[name] or False) != value for name, value in STOCK_VALUES.items() if name not in ignore):
            return False
        if any(not is_html_empty(self[name]) for name in HTML_FIELDS):
            return False
        if self.decoration_image:
            return False
        return self._om_sections() == DEFAULT_SECTIONS

    def _om_lang1(self):
        self.ensure_one()
        if self.receipt_lang == 'fixed' and self.receipt_lang_code:
            return self.receipt_lang_code
        if self.receipt_lang == 'company':
            lang = (self.company_id or self.env.company).partner_id.lang
            if lang and lang in dict(self.env['res.lang'].get_installed()):
                return lang
        return self.env.lang or 'en_US'

    @api.depends('decoration')
    def _compute_logo_white(self):
        for layout in self:
            layout.logo_white = _is_dark(layout._om_header_background())

    def _om_header_background(self):
        """Background colour of the header block, False when the header has none."""
        self.ensure_one()
        return DARK_HEADER_COLOR if self.decoration == 'dark_header' else False

    def _om_accents(self):
        self.ensure_one()
        if self.bw_mode:
            return '#000000', '#000000'
        accent = self.accent_color or '#000000'
        return accent, self.accent_color_2 or accent

    def _om_script_font_css(self):
        with file_open('om_pos_receipt_designer/static/fonts/DancingScript-SemiBold-Latin.ttf', 'rb') as font:
            data = base64.b64encode(font.read()).decode()
        return f"@font-face {{ font-family: 'OmScript'; src: url(data:font/ttf;base64,{data}) format('truetype'); }}"

    def _om_receipt_css(self):
        self.ensure_one()
        rules = []
        width = PAPER_WIDTH_PX[self.paper_width]
        if self.paper_width != '80':
            rules.append(f"#pos-receipt {{ width: {width}px !important; }}")
        if self.font_family == 'mono':
            rules.append("#pos-receipt, #pos-receipt * { font-family: 'Courier New', Courier, monospace !important; }")
        scale = FONT_SCALE[self.font_size] * (0.78 if self.paper_width == '58' else 1.0)
        if scale != 1.0:
            for selector, size, height in STOCK_TEXT_SIZES:
                target = f"#pos-receipt {selector}" if selector else "#pos-receipt"
                rules.append(
                    f"{target} {{ font-size: {round(size * scale)}px !important;"
                    f" line-height: {round(height * scale)}px !important; }}")
        rules += [
            "#pos-receipt .om-title { font-size: 30px; font-weight: bold; letter-spacing: 1px; }",
            f"#pos-receipt .om-logo {{ text-align: {self.logo_align}; }}",
            f"#pos-receipt .om-logo img {{ width: {LOGO_WIDTH[self.logo_size]}% !important; }}",
            "#pos-receipt .om-company table, #pos-receipt .om-company tbody, #pos-receipt .om-company tr,"
            " #pos-receipt .om-company td { display: block; width: 100% !important; text-align: center !important; }",
            "#pos-receipt .om-sep { border-top: 2px dashed #000000; margin: 10px 0; height: 0; }",
            "#pos-receipt .om-text p { margin: 0; }",
            "#pos-receipt .om-tax-table { width: 100%; border-collapse: collapse; }",
            "#pos-receipt .om-tax-table th, #pos-receipt .om-tax-table td { padding: 2px 0; }",
            "#pos-receipt .om-tax-table th { border-bottom: 1px solid #000000; }",
            f"#pos-receipt .om-qr {{ width: {QR_WIDTH[self.qr_size]}%; }}",
            "#pos-receipt td.text-end { white-space: nowrap; }",
            "#pos-receipt .om-barcode { width: 80%; height: 70px !important; }",
            "#pos-receipt .om-attributes { padding-left: 16px; }",
        ]
        if self.big_total:
            rules += [
                "#pos-receipt td[name=total], #pos-receipt .total-amount { font-size: 42px !important;"
                " line-height: 56px !important; }",
            ]
        if self.big_order_number:
            rules += [
                "#pos-receipt div[name=tracking-number] .text-insane { font-size: 80px !important;"
                " line-height: 96px !important; font-weight: bold; }",
            ]
        if self.line_indent:
            rules.append("#pos-receipt tr[name=combo-child-line] td:first-child { width: 10% !important; }")
        if self.qty_position == 'after':
            rules.append("#pos-receipt .om-qty-after { white-space: nowrap; padding: 0 6px; }")
        rules += self._om_design_css(scale)
        return Markup("\n".join(rules))

    def _om_design_css(self, scale):
        """Rules of the design options (brand, blocks, colours, decorations)."""
        accent, _accent2 = self._om_accents()
        size = lambda px: round(px * scale)  # noqa: E731
        rules = [
            "#pos-receipt { -webkit-print-color-adjust: exact; print-color-adjust: exact; }",
            "#pos-receipt body > div { position: relative; }",
            f"#pos-receipt .om-accent {{ color: {accent}; }}",
            f"#pos-receipt .om-icon img {{ width: {ICON_WIDTH[self.logo_size]}px !important; }}",
            f"#pos-receipt .om-brand-name {{ font-size: {size(BRAND_SIZE[self.brand_size])}px; line-height: 1.15;"
            f" font-weight: bold; color: {accent}; }}",
            f"#pos-receipt .om-tagline {{ font-size: {size(19)}px; line-height: 1.3; }}",
            "#pos-receipt .om-l2 { display: block; font-size: 0.75em; font-weight: normal; }",
            "#pos-receipt .om-l2i { font-weight: normal; margin: 0 8px; }",
            f"#pos-receipt .om-info, #pos-receipt .om-info td {{ font-size: {size(21)}px;"
            f" line-height: {size(30)}px; }}",
            f"#pos-receipt .om-info .text-large {{ font-size: {size(28)}px; line-height: {size(38)}px; }}",
            "#pos-receipt .om-info { margin: 8px 0; }",
            "#pos-receipt .om-info-table { width: 100%; border-collapse: collapse; }",
            "#pos-receipt .om-info-table td { padding: 1px 0; vertical-align: top; text-align: start; }",
            "#pos-receipt .om-info-table td.om-k { white-space: nowrap; width: 1%; padding-right: 6px; }",
            "#pos-receipt .om-info-table td.om-c { width: 1%; padding-right: 8px; }",
            f"#pos-receipt .om-rule {{ border-top: 1px solid {accent}; height: 0; margin: 6px 0; }}",
            "#pos-receipt .om-lines { width: 100%; border-collapse: collapse; }",
            f"#pos-receipt .om-lines th {{ font-weight: bold; padding: 4px 2px; border-top: 1px solid {accent};"
            f" border-bottom: 1px solid {accent}; vertical-align: bottom; }}",
            "#pos-receipt .om-lines td { padding: 3px 2px; vertical-align: top; }",
            "#pos-receipt .om-lines td.om-num, #pos-receipt .om-lines th.om-num { text-align: right;"
            " white-space: nowrap; }",
            "#pos-receipt .om-lines td.om-qty, #pos-receipt .om-lines th.om-qty { text-align: center;"
            " white-space: nowrap; }",
            "#pos-receipt .om-lines tr.om-combo-child td.om-name { padding-left: 18px; }",
            f"#pos-receipt .om-lines tbody tr:last-child td {{ border-bottom: 1px solid {accent};"
            " padding-bottom: 6px; }",
            "#pos-receipt .om-lines .om-sub { font-size: 0.8em; }",
            "#pos-receipt .om-totals { width: 100%; border-collapse: collapse; }",
            "#pos-receipt .om-totals td { padding: 2px 0; vertical-align: top; }",
            "#pos-receipt .om-totals td.text-end { white-space: nowrap; }",
            "#pos-receipt .om-pay-icon { height: 1em; vertical-align: middle; margin-right: 4px; }",
            "#pos-receipt .om-orn { width: 22%; vertical-align: middle; }",
            "#pos-receipt .om-orn img { width: 100%; }",
            "#pos-receipt .om-orn-tower img { width: 70%; }",
            "#pos-receipt .om-footer-icon { width: 34px; margin-top: 6px; }",
            "#pos-receipt .om-deco-top, #pos-receipt .om-deco-bottom { margin: 0 -3px; line-height: 0; }",
            "#pos-receipt .om-deco-top img, #pos-receipt .om-deco-bottom img { width: 100%; display: block; }",
            "#pos-receipt .om-deco-img { width: 100%; display: block; }",
            "#pos-receipt .om-side-img { position: absolute; right: 0; bottom: 12%; width: 38%; opacity: 0.35;"
            " z-index: 0; }",
            "#pos-receipt .om-qr-side td { vertical-align: middle; }",
            "#pos-receipt .om-qr-side img { width: 100%; }",
            f"#pos-receipt .om-thank-you {{ color: {accent}; }}",
            f"#pos-receipt .om-script {{ font-family: 'OmScript', cursive !important; font-weight: normal;"
            f" font-size: {size(44)}px; line-height: 1.2; }}",
        ]
        if 'script' in (self.thank_you_style, self.brand_font):
            rules.insert(0, self._om_script_font_css())
        if self.brand_font == 'serif':
            rules.append("#pos-receipt .om-brand-name { font-family: Georgia, 'Times New Roman', serif !important; }")
        elif self.brand_font == 'spaced':
            rules.append("#pos-receipt .om-brand-name { font-family: Georgia, 'Times New Roman', serif !important;"
                         " font-weight: normal; letter-spacing: 5px; text-transform: uppercase; }")
        elif self.brand_font == 'script':
            rules.append("#pos-receipt .om-brand-name { font-family: 'OmScript', cursive !important;"
                         " font-weight: normal; }")
        total_cells = ("#pos-receipt tr.om-total-row td, #pos-receipt td[name=total],"
                       " #pos-receipt td[name=total] + td")
        if self.total_style == 'bold':
            rules.append(f"{total_cells} {{ font-weight: bold; font-size: {size(34)}px; line-height: 1.4;"
                         f" border-top: 2px solid {accent}; padding-top: 4px; }}")
        elif self.total_style == 'double':
            rules.append(f"{total_cells} {{ font-weight: bold; font-size: {size(34)}px; line-height: 1.4;"
                         f" border-top: 2px solid {accent}; border-bottom: 6px double {accent}; padding: 4px 0; }}")
        elif self.total_style == 'band':
            rules.append(f"{total_cells} {{ font-weight: bold; font-size: {size(32)}px; line-height: 1.4;"
                         f" background-color: {accent}; color: #ffffff; padding: 6px 10px; }}")
        if self.decoration == 'dark_header':
            rules.append(f"#pos-receipt .om-header {{ background-color: {DARK_HEADER_COLOR}; color: #ffffff;"
                         " margin: 0 -3px 0 -3px; padding: 18px 10px 4px 10px; }")
            rules.append(f"#pos-receipt .om-header .om-tagline {{ color: {accent}; }}")
            rules.append("#pos-receipt .om-header * { background: transparent !important; }")
        if self.logo_white and _is_dark(self._om_header_background()):
            # a dark logo would vanish on the dark header: printed in white
            rules.append("#pos-receipt .om-header .om-logo:not(.om-icon) img { filter: brightness(0) invert(1); }")
        if self.frame != 'none':
            rules.append(f"#pos-receipt body > div {{ border-left: 5px double {accent};"
                         f" border-right: 5px double {accent}; }}")
            if self.frame == 'double':
                rules.append(f"#pos-receipt body > div {{ border-top: 5px double {accent};"
                             f" border-bottom: 5px double {accent};"
                             " padding: 8px !important; }")
        if self.bw_mode:
            rules.append("#pos-receipt img.om-deco-img, #pos-receipt img.om-side-img { -webkit-filter: grayscale(1);"
                         " filter: grayscale(1); }")
        return rules

    def _om_receipt_options(self):
        """Options of the layout as used by the receipt templates, False for the standard receipt."""
        self.ensure_one()
        if self._om_is_stock():
            return False
        if self._om_is_stock(ignore=('show_powered_by',)):
            # the standard receipt without "Powered by": printed by the standard templates
            return {'stock_receipt': True}
        options = {name: self[name] or False for name in STOCK_VALUES}
        for name in HTML_FIELDS:
            options[name] = False if is_html_empty(self[name]) else self[name]
        sections = self._om_sections()
        options.update({
            'sections': False if sections == DEFAULT_SECTIONS else sections,
            'css': self._om_receipt_css(),
            'social_links': [line.strip() for line in (self.social_links or '').splitlines() if line.strip()],
            'width_px': PAPER_WIDTH_PX[self.paper_width],
        })
        options.update(self._om_design_options())
        return options

    def _om_labels(self):
        """Words of the design in the receipt language (l1) and in the second language (l2, False when none)."""
        self.ensure_one()
        lang1 = self._om_lang1()
        l1 = {code: _translate_label(term, lang1) or term._source for code, term in LABELS}
        l2 = False
        if self.second_lang and self.second_lang != lang1:
            own = {label.code: label.value for label in self.label_ids if label.value}
            l2 = {code: own.get(code) or _translate_label(term, self.second_lang) or False for code, term in LABELS}
            # never the same word twice
            l2 = {code: word if word != l1[code] else False for code, word in l2.items()}
        return lang1, l1, l2

    def _om_design_options(self):
        self.ensure_one()
        accent, accent2 = self._om_accents()
        lang1, l1, l2 = self._om_labels()
        installed = dict(self.env['res.lang'].get_installed())
        # texts typed in the layout are read in the receipt language when it is installed
        layout1 = self.with_context(lang=lang1) if lang1 in installed else self
        values = {name: layout1[name] or False for name in TRANSLATED_TEXTS}
        for name in ('header_text', 'footer_text', 'return_policy'):
            values[name] = False if is_html_empty(layout1[name]) else layout1[name]
        if self.second_lang and self.second_lang != lang1:
            # second language texts: typed ones, else the translation of the first ones
            layout2 = self.with_context(lang=self.second_lang) if self.second_lang in installed else False
            for name, name2 in (('thank_you_text', 'thank_you_text_2'), ('tagline', 'tagline_2'),
                                ('thank_you_subline', 'thank_you_subline_2')):
                if not self[name2] and layout2 and layout2[name] and layout2[name] != values[name]:
                    values[name2] = layout2[name]
        top, bottom = receipt_art.decoration_uris(self.decoration, accent, accent2)
        if self.decoration == 'zigzag' and self.bw_mode:
            top = bottom = False
        frame_strip = receipt_art.arches_uri(accent) if self.frame == 'arabesque' else False
        ornament_left = ornament_right = False
        if self.ornament == 'lines':
            ornament_left = ornament_right = receipt_art.line_uri(accent)
        elif self.ornament == 'sprigs':
            ornament_left, ornament_right = receipt_art.sprig_uri(accent), receipt_art.sprig_uri(accent, flip=True)
        elif self.ornament == 'blossom':
            colour = '#000000' if self.bw_mode else (self.accent_color_2 or '#E89AB0')
            ornament_left = ornament_right = receipt_art.blossom_uri(colour)
        elif self.ornament == 'maple':
            ornament_right = receipt_art.maple_uri(accent2)
        elif self.ornament == 'tower':
            ornament_left = receipt_art.tower_uri(accent)
        image = False
        if self.decoration_image:
            mimetype = 'image/svg+xml' if self.decoration_image[:4] in (b'PD94', b'PHN2') else 'image/png'
            image = f"data:{mimetype};base64,{self.decoration_image.decode()}"
        values.update({
            'lang1': lang1,
            'l1': l1,
            'l2': l2,
            'rtl_lang1': _lang_is_rtl(self.env, lang1),
            'rtl2': _lang_is_rtl(self.env, self.second_lang) if l2 else False,
            'accent': accent,
            'icon_uri': receipt_art.icon_uri(self.header_icon, accent, self.header_icon_style == 'circle'),
            'footer_icon_uri': receipt_art.icon_uri(self.footer_icon, accent),
            'contactless_uri': receipt_art.contactless_uri('#000000'),
            'deco_top': top,
            'deco_bottom': bottom,
            'header_curve': receipt_art.header_curve_uri(accent) if self.decoration == 'dark_header' else False,
            'frame_strip': frame_strip,
            'orn_left': ornament_left,
            'orn_right': ornament_right,
            'orn_left_class': 'om-orn om-orn-tower' if self.ornament == 'tower' else 'om-orn',
            'deco_image': image,
            'ty_class': ('om-thank-you om-script' if self.thank_you_style == 'script'
                         else 'om-thank-you text-large text-bold'),
            'unit_uom': self.env.ref('uom.product_uom_unit', raise_if_not_found=False).name or 'Units',
        })
        return values

    def _om_preview_order(self):
        self.ensure_one()
        if self.preview_order_id:
            return self.preview_order_id
        PosOrder = self.env['pos.order']
        domain = [('state', 'in', ('paid', 'done'))]
        configs = self.config_ids._origin if self.config_ids else self.config_ids
        if configs:
            order = PosOrder.search(domain + [('config_id', 'in', configs.ids)], order='id desc', limit=1)
            if order:
                return order
        return PosOrder.search(domain, order='id desc', limit=1)

    # Design gallery (New button of the layouts, "Choose a design" in the settings).
    # The designs come from the code (TEMPLATES and their presets), not from records: no layout exists
    # until the user picks a design, and deleting or editing layouts never removes a design.
    @api.model
    def _om_preset_values(self, key):
        values = dict(STOCK_VALUES, **dict.fromkeys(HTML_FIELDS, False))
        values.update(template_presets(self.env).get(key, {}))
        words = values.pop('label_words', {})
        values['template'] = key
        values['label_ids'] = [fields.Command.create({'code': code, 'value': words.get(code, False)})
                               for code, _label in LABEL_CODES]
        return values

    @api.model
    def om_gallery_designs(self):
        """Built-in designs (with their gallery tags) and the user's own layouts."""
        labels = dict(self._fields['template']._description_selection(self.env))
        presets = template_presets(self.env)
        designs = [{
            'key': 'blank', 'name': self.env._("Blank (Odoo standard)"), 'tags': ['Retail', '80mm', 'B&W thermal'],
            'country': False, 'mine': False,
        }]
        # the designs first, then the layouts close to the standard receipt
        for key, _name in TEMPLATES[11:] + TEMPLATES[:11]:
            values = dict(STOCK_VALUES, **presets.get(key, {}))
            tags = list(TEMPLATE_TAGS.get(key, []))
            if TEMPLATE_COUNTRY.get(key):
                tags.append('Country')
            if values['bw_mode'] or not values['accent_color']:
                tags.append('B&W thermal')
            tags.append('58mm' if values['paper_width'] == '58' else '80mm')
            designs.append({'key': key, 'name': labels.get(key, key), 'tags': tags,
                            'country': TEMPLATE_COUNTRY.get(key, False), 'mine': False})
        # own layouts, in the companies the user works in (record rules)
        for layout in self.search([('active', '=', True)]):
            tags = ['58mm' if layout.paper_width == '58' else '80mm']
            if layout.bw_mode or not layout.accent_color:
                tags.append('B&W thermal')
            designs.append({'key': f'layout_{layout.id}', 'name': layout.name, 'tags': tags, 'country': False,
                            'mine': True})
        return designs

    @api.model
    def _om_gallery_source(self, key):
        """(layout or False, preset values or False) of a gallery key."""
        if key and key.startswith('layout_'):
            layout = self.search([('id', '=', int(key[len('layout_'):]))])
            return layout, False
        if key in dict(TEMPLATES):
            return False, self._om_preset_values(key)
        return False, False

    @api.model
    def _om_sample_order(self, config_id=False):
        PosOrder = self.env['pos.order']
        domain = [('state', 'in', ('paid', 'done'))]
        if config_id:
            domain.append(('config_id', '=', config_id))
        orders = PosOrder.search(domain, order='id desc', limit=30)
        if not orders and config_id:
            return self._om_sample_order()
        # a realistic sample: a few lines, none with a zero quantity
        clean = orders.filtered(lambda order: all(line.qty for line in order.lines))
        short = clean.filtered(lambda order: 2 <= len(order.lines) <= 4)
        return short[:1] or clean[:1] or orders[:1]

    def _om_render_receipt(self, order, options):
        data = order.with_context(om_receipt_options=options).order_receipt_generate_data()
        return str(self.env['ir.qweb']._render('point_of_sale.pos_order_receipt', data))

    @api.model
    def om_gallery_previews(self, keys, config_id=False):
        """Receipt HTML of gallery designs for a sample order, rendered from the preset values in memory."""
        order = self._om_sample_order(config_id)
        if not order:
            return {}
        result = {}
        for key in keys:
            try:
                layout, values = self._om_gallery_source(key)
                if values:
                    layout = self.new(values)
                options = layout._om_receipt_options() if layout else False
                result[key] = self._om_render_receipt(order, options)
            except Exception:  # a broken design must not block the gallery
                _logger.exception("Receipt gallery preview failed for %s", key)
                result[key] = False
        return result

    @api.model
    def om_gallery_use(self, key, config_id=False):
        """New layout from a design (or a copy of an own layout, or blank), set on the point of sale when given."""
        layout, values = self._om_gallery_source(key)
        labels = dict(self._fields['template']._description_selection(self.env))
        if layout:
            layout = layout.copy({'name': self.env._("%(design)s (copy)", design=layout.name)})
        elif values:
            values['name'] = labels.get(key, key)
            layout = self.create(values)
        else:
            values = self._om_preset_values('classic')
            values['name'] = self.env._("Standard Receipt")
            layout = self.create(values)
        if config_id:
            config = self.env['pos.config'].browse(config_id)
            layout.company_id = config.company_id
            config.om_receipt_layout_id = layout
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Receipt Designer"),
            'res_model': self._name,
            'res_id': layout.id,
            'view_mode': 'form',
            'views': [[False, 'form']],
            'target': 'current',
        }

    @api.depends(lambda self: self._om_option_fields() + [
        'label_ids', 'label_ids.value', 'section_ids', 'section_ids.sequence', 'section_ids.code', 'preview_order_id'])
    def _compute_preview_html(self):
        for layout in self:
            try:
                order = layout._om_preview_order()
            except AccessError:
                order = self.env['pos.order']
            if not order:
                layout.preview_html = False
                continue
            try:
                layout.preview_html = layout._om_render_receipt(order, layout._om_receipt_options())
            except AccessError:
                layout.preview_html = False
            except Exception:  # the preview must never block the form
                _logger.exception("Receipt preview failed for layout %s", layout.display_name)
                layout.preview_html = False


class OmPosReceiptSection(models.Model):
    _name = 'om.pos.receipt.section'
    _description = 'POS Receipt Section'
    _order = 'sequence, id'

    layout_id = fields.Many2one('om.pos.receipt.layout', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    code = fields.Selection(SECTION_CODES, string='Section', required=True)

    _code_uniq = models.Constraint('unique(layout_id, code)', 'Each section can appear once in a layout.')


class OmPosReceiptLabel(models.Model):
    _name = 'om.pos.receipt.label'
    _description = 'POS Receipt Word in the Second Language'
    _order = 'id'

    layout_id = fields.Many2one('om.pos.receipt.layout', required=True, ondelete='cascade', index=True)
    code = fields.Selection(LABEL_CODES, string='Word', required=True, readonly=True)
    translation = fields.Char(compute='_compute_translation')
    value = fields.Char('Your Word', help="Printed instead of the translation.")

    _code_uniq = models.Constraint('unique(layout_id, code)', 'Each word can appear once in a layout.')

    @api.depends('code', 'layout_id.second_lang')
    def _compute_translation(self):
        terms = dict(LABELS)
        for label in self:
            lang = label.layout_id.second_lang
            label.translation = label.code and lang and _translate_label(terms[label.code], lang) or False
