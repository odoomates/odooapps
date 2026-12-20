import base64
import json
import logging
import math
import re
from collections import OrderedDict

import lxml.html
from lxml import etree
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount, format_date, format_datetime, formatLang, html_sanitize, is_html_empty
from odoo.tools.image import image_data_uri

from .designs import design_mtime, design_values, load_designs
from .pdf_stamp import first_page, stamp_pdf

_logger = logging.getLogger(__name__)

DESIGNED_VIEW = 'om_report_layout.external_layout_designed'
# company texts of Document Layout that a header or footer can print: {placeholder: field of res.company}
COMPANY_TEXTS = {
    'company_details': 'company_details',
    'company_tagline': 'report_header',
    'company_footer': 'report_footer',
}
# set once a QR code could not be drawn (the warning is logged once per process)
_QR_PROBLEM = []
# rendered gallery previews: {cache key: html}, the most recent last
_GALLERY_CACHE = OrderedDict()
_GALLERY_CACHE_SIZE = 200

BAND_MODES = [
    ('designed', 'Designed'),
    ('image', 'Image (letterhead)'),
    ('odoo', 'Odoo style'),
    ('blank', 'Blank space (pre-printed paper)'),
]
IMAGE_FITS = [
    ('width', 'Full page width'),
    ('fit', 'Fit in the band'),
    ('stretch', 'Fill the band'),
]
ALIGNS = [('left', 'Left'), ('center', 'Center'), ('right', 'Right')]
FIRST_PAGE_MODES = [
    ('same', 'Same as the other pages'),
    ('image', 'Image'),
    ('html', 'Own text'),
    ('blank', 'Blank'),
]
PAGE_NUMBER_FORMATS = [
    ('page_of', 'Page 1 of 3'),
    ('slash', '1 / 3'),
    ('page', 'Page 1'),
    ('dash', '- 1 -'),
    ('custom', 'Own text'),
]
PAGE_NUMBER_POSITIONS = [
    ('footer_left', 'Footer, left'),
    ('footer_center', 'Footer, center'),
    ('footer_right', 'Footer, right'),
    ('header_left', 'Header, left'),
    ('header_center', 'Header, center'),
    ('header_right', 'Header, right'),
]
PAPER_SIZES = [('A4', 'A4'), ('Letter', 'US Letter'), ('Legal', 'US Legal'), ('A5', 'A5')]
# the report fonts of Odoo (the font of the company documents) and a serif font
FONT_FAMILIES = [
    ('default', 'Font of the company'),
    ('Lato', 'Lato'),
    ('Roboto', 'Roboto'),
    ('Open_Sans', 'Open Sans'),
    ('Montserrat', 'Montserrat'),
    ('Oswald', 'Oswald'),
    ('Raleway', 'Raleway'),
    ('Tajawal', 'Tajawal'),
    ('Noto_Sans_Mono', 'Noto Sans Mono'),
    ('sans', 'Sans serif'),
    ('serif', 'Serif'),
    ('mono', 'Monospace'),
]
FONT_STACKS = {
    key: f'{key}, sans-serif' for key, _label in FONT_FAMILIES if key not in ('default', 'sans', 'serif', 'mono')
}
FONT_STACKS['sans'] = 'Lato, "DejaVu Sans", Arial, sans-serif'
FONT_STACKS['mono'] = '"DejaVu Sans Mono", "Courier New", monospace'
FONT_STACKS['Noto_Sans_Mono'] = 'Noto_Sans_Mono, monospace'
FONT_STACKS['serif'] = 'Georgia, "DejaVu Serif", "Times New Roman", serif'
TABLE_STYLES = [
    ('light', 'Light'),
    ('boxed', 'Boxed'),
    ('bold', 'Bold'),
    ('striped', 'Striped'),
    ('bubble', 'Bubble'),
    ('column', 'Column'),
    ('compact', 'Compact'),
]
ACCENT_BARS = [
    ('none', 'None'),
    ('top', 'Top of the header'),
    ('bottom', 'Bottom of the footer'),
    ('both', 'Top and bottom'),
    ('left', 'Left of the header and footer'),
]
COLOR_RE = re.compile(r'#[0-9a-fA-F]{3,8}')

# fields of a layout copied by the export and the import, in this order
EXPORT_FIELDS = [
    'name', 'header_mode', 'header_height', 'header_image', 'header_image_fit', 'header_image_align',
    'header_html_left', 'header_html_center', 'header_html_right', 'header_border',
    'footer_mode', 'footer_height', 'footer_image', 'footer_image_fit', 'footer_image_align',
    'footer_html_left', 'footer_html_center', 'footer_html_right', 'footer_border',
    'first_page_header', 'first_header_image', 'first_header_html',
    'first_page_footer', 'first_footer_image', 'first_footer_html', 'last_page_html',
    'page_number', 'page_number_format', 'page_number_text', 'page_number_position', 'page_number_first',
    'background_type', 'background_image', 'background_pdf', 'background_pages',
    'margin_left', 'margin_right', 'header_gap', 'footer_gap', 'paper_format', 'orientation',
    'font_size', 'font_family', 'text_color', 'header_text_color', 'footer_text_color',
    'header_bg_color', 'footer_bg_color', 'line_color', 'line_width', 'accent_color', 'accent_bar', 'accent_width',
    'body_font', 'body_primary_color', 'body_secondary_color', 'table_style', 'apply_internal',
]
BINARY_EXPORT_FIELDS = {'header_image', 'footer_image', 'first_header_image', 'first_footer_image',
                        'background_image', 'background_pdf'}

PLACEHOLDER_RE = re.compile(r'\{\{\s*([a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*)\s*\}\}')
PLACEHOLDER_ROOTS = ('object', 'company', 'user')
SPECIAL_PLACEHOLDERS = [
    ('company_logo', 'Company logo'),
    ('print_date', 'Print date'),
    ('print_datetime', 'Print date and time'),
    ('page', 'Page number'),
    ('topage', 'Number of pages'),
    ('company_details', 'Company details (Document Layout)'),
    ('company_tagline', 'Company tagline (Document Layout)'),
    ('company_footer', 'Company footer text (Document Layout)'),
    ('qr_document', 'QR code of the document reference'),
    ('qr_website', 'QR code of the company website'),
]
# field types a placeholder can print; html, binary, json and properties never print
PRINTABLE_TYPES = {'char', 'text', 'integer', 'float', 'monetary', 'date', 'datetime', 'selection',
                   'many2one', 'many2many', 'one2many', 'boolean'}
# toggles the elements of the first page / the other pages in the header and footer of the PDF
PAGE_SCRIPT = Markup(
    "<script>(function(){var v={},q=document.location.search.substring(1).split('&');"
    "for(var i=0;i<q.length;i++){var z=q[i].split('=',2);v[z[0]]=unescape(z[1]||'');}"
    "var p=parseInt(v.sitepage||'1',10),n=parseInt(v.sitepages||'1',10);"
    "var e=document.querySelectorAll('[data-om-page]');for(var j=0;j<e.length;j++){"
    "var w=e[j].getAttribute('data-om-page');"
    "var s=w==='first'?p===1:w==='notfirst'?p!==1:w==='last'?p===n:w==='notlast'?p!==n:true;"
    "if(!s){e[j].style.display='none';}}})();</script>"
)


def _hex_color(value):
    """#rrggbb of a colour written as #rgb or #rrggbb, else False."""
    if not value or not re.fullmatch(r'#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})', value):
        return False
    value = value[1:]
    if len(value) == 3:
        value = ''.join(c * 2 for c in value)
    return f'#{value.lower()}'


def _rgb(value):
    value = _hex_color(value) or '#212529'
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _mix_white(value, white):
    """The colour mixed with a share of white (as Sass mix(white, colour, share))."""
    r, g, b = (round(255 * white + c * (1 - white)) for c in _rgb(value))
    return f'#{r:02x}{g:02x}{b:02x}'


def _contrast(value):
    """Black or white text on a background colour (as Odoo's report colour contrast)."""
    r, g, b = _rgb(value)
    lightness = (max(r, g, b) + min(r, g, b)) / 2 / 255
    return '#000000' if lightness > 0.5 else '#ffffff'


class OmReportLayout(models.Model):
    _name = 'om.report.layout'
    _description = 'Report Layout'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 ondelete='cascade', index=True)
    is_company_default = fields.Boolean(
        'Company default', compute='_compute_is_company_default', inverse='_inverse_is_company_default',
        help='The company prints its documents with this layout when no condition and no report chooses another one.')

    # header
    header_mode = fields.Selection(BAND_MODES, 'Header', default='designed', required=True)
    header_height = fields.Float(default=30, help='Height of the header band, in millimetres.')
    header_image = fields.Image('Header image', max_width=2480, max_height=1200)
    header_image_fit = fields.Selection(IMAGE_FITS, 'Header image size', default='width', required=True)
    header_image_align = fields.Selection(ALIGNS, 'Header image alignment', default='center', required=True)
    header_html_left = fields.Html('Header left', translate=True, sanitize_attributes=True, sanitize_style=True)
    header_html_center = fields.Html('Header center', translate=True, sanitize_attributes=True, sanitize_style=True)
    header_html_right = fields.Html('Header right', translate=True, sanitize_attributes=True, sanitize_style=True)
    header_border = fields.Boolean('Line under the header', default=True)

    # footer
    footer_mode = fields.Selection(BAND_MODES, 'Footer', default='designed', required=True)
    footer_height = fields.Float(default=20, help='Height of the footer band, in millimetres.')
    footer_image = fields.Image('Footer image', max_width=2480, max_height=1200)
    footer_image_fit = fields.Selection(IMAGE_FITS, 'Footer image size', default='width', required=True)
    footer_image_align = fields.Selection(ALIGNS, 'Footer image alignment', default='center', required=True)
    footer_html_left = fields.Html('Footer left', translate=True, sanitize_attributes=True, sanitize_style=True)
    footer_html_center = fields.Html('Footer center', translate=True, sanitize_attributes=True, sanitize_style=True)
    footer_html_right = fields.Html('Footer right', translate=True, sanitize_attributes=True, sanitize_style=True)
    footer_border = fields.Boolean('Line above the footer', default=True)
    odoo_style_view_id = fields.Many2one(
        'ir.ui.view', 'Odoo style', domain="[('type', '=', 'qweb'), ('key', '=like', 'web.external_layout_%')]",
        help='Odoo layout whose header or footer is kept when a band uses "Odoo style".')

    # first and last page
    first_page_header = fields.Selection(FIRST_PAGE_MODES, 'First page header', default='same', required=True)
    first_header_image = fields.Image('First page header image', max_width=2480, max_height=1200)
    first_header_html = fields.Html('First page header text', translate=True, sanitize_attributes=True,
                                sanitize_style=True)
    first_page_footer = fields.Selection(FIRST_PAGE_MODES, 'First page footer', default='same', required=True)
    first_footer_image = fields.Image('First page footer image', max_width=2480, max_height=1200)
    first_footer_html = fields.Html('First page footer text', translate=True, sanitize_attributes=True,
                                sanitize_style=True)
    last_page_html = fields.Html(
        'Last page block', translate=True, sanitize_attributes=True, sanitize_style=True,
        help='Printed once, at the end of each document: terms, bank details, signature...')

    # page numbers
    page_number = fields.Boolean('Page numbers', default=True)
    page_number_format = fields.Selection(PAGE_NUMBER_FORMATS, 'Format', default='page_of', required=True)
    page_number_text = fields.Char(
        'Own format', translate=True, default='Page {page} of {total}',
        help='{page} is the page number, {total} the number of pages of the document.')
    page_number_position = fields.Selection(PAGE_NUMBER_POSITIONS, 'Position', default='footer_right',
                                            required=True)
    page_number_first = fields.Boolean('On the first page', default=True)

    # background and watermark
    background_type = fields.Selection(
        [('none', 'None'), ('image', 'Image'), ('pdf', 'PDF page')], 'Background', default='none', required=True)
    background_image = fields.Image('Background image', max_width=2480, max_height=3508)
    background_pdf = fields.Binary('Background PDF', attachment=True)
    background_pdf_name = fields.Char()
    background_pages = fields.Selection(
        [('all', 'All pages'), ('first', 'First page only')], 'Background on', default='all', required=True)
    watermark_ids = fields.One2many('om.report.layout.watermark', 'layout_id', 'Watermarks', copy=True)

    # page
    margin_left = fields.Float(default=11, help='Left margin of the body, in millimetres.')
    margin_right = fields.Float(default=11, help='Right margin of the body, in millimetres.')
    header_gap = fields.Integer('Space under the header', default=4, help='In millimetres.')
    footer_gap = fields.Integer('Space above the footer', default=4, help='In millimetres.')
    paper_format = fields.Selection(PAPER_SIZES, 'Paper size', default='A4', required=True)
    orientation = fields.Selection([('Portrait', 'Portrait'), ('Landscape', 'Landscape')],
                                   default='Portrait', required=True)
    paperformat_id = fields.Many2one('report.paperformat', 'Own paper format', readonly=True, copy=False,
                                     ondelete='set null')
    font_size = fields.Integer('Header and footer font size', default=9, help='In points.')
    text_color = fields.Char('Header and footer text colour', default='#333333')
    font_family = fields.Selection(FONT_FAMILIES, 'Header and footer font', default='default', required=True)
    body_font = fields.Selection(FONT_FAMILIES, 'Document font', default='default', required=True,
                                 help='Font of the body of the documents printed with this layout.')
    body_primary_color = fields.Char(
        'Primary colour', help='Titles and totals of the documents printed with this layout. Empty: the colour of '
                               'the company (Document Layout).')
    body_secondary_color = fields.Char(
        'Secondary colour', help='Labels and table headers of the documents printed with this layout. Empty: the '
                                 'colour of the company.')
    table_style = fields.Selection(
        TABLE_STYLES, 'Tables', help='Design of the tables of the documents printed with this layout. Empty: the '
                                     'table design of the company.')
    header_text_color = fields.Char('Header text colour', help='Leave empty to use the text colour.')
    footer_text_color = fields.Char('Footer text colour', help='Leave empty to use the text colour.')
    header_bg_color = fields.Char('Header background colour')
    footer_bg_color = fields.Char('Footer background colour')
    line_color = fields.Char('Line colour', default='#999999')
    line_width = fields.Float('Line width', default=1, help='In pixels.')
    accent_color = fields.Char('Accent colour', default='#714B67')
    accent_bar = fields.Selection(ACCENT_BARS, 'Accent bar', default='none', required=True)
    accent_width = fields.Float('Accent bar width', default=3, help='In millimetres.')
    apply_internal = fields.Boolean(
        'Also for internal reports',
        help='Use this header and footer for the technical reports too (they print with the internal layout).')

    rule_ids = fields.One2many('om.report.layout.rule', 'layout_id', 'Conditions')
    report_ids = fields.Many2many(
        'ir.actions.report', string='Reports', compute='_compute_report_ids', inverse='_inverse_report_ids',
        domain="[('report_type', 'like', 'qweb-pdf'), ('model', '!=', False)]",
        help='Reports that print with this layout in the company of the layout.')
    report_count = fields.Integer('Number of reports', compute='_compute_report_ids')

    # designer
    preview_report_id = fields.Many2one(
        'ir.actions.report', 'Preview report',
        domain="[('report_type', 'like', 'qweb-pdf'), ('model', '!=', False)]")
    preview_record = fields.Reference(selection='_selection_preview_models', string='Preview document')
    preview_html = fields.Text('Preview', compute='_compute_preview_html')
    placeholder_root = fields.Selection(
        [('object', 'Document'), ('company', 'Company'), ('user', 'Printed by'), ('special', 'Other')],
        'Field of', default='object', store=False)
    placeholder_model = fields.Char(compute='_compute_placeholder_model')
    placeholder_path = fields.Char('Field', store=False)
    placeholder_special = fields.Selection(SPECIAL_PLACEHOLDERS, 'Value', default='company_logo', store=False)
    placeholder_token = fields.Char('Code to paste', compute='_compute_placeholder_token')

    _check_heights = models.Constraint(
        'CHECK(header_height >= 0 AND footer_height >= 0 AND margin_left >= 0 AND margin_right >= 0 '
        'AND header_gap >= 0 AND footer_gap >= 0)',
        'Heights, margins and spaces cannot be negative.',
    )

    # ------------------------------------------------------------------
    # computes
    # ------------------------------------------------------------------

    @api.depends('company_id.om_report_layout_id')
    def _compute_is_company_default(self):
        for layout in self:
            layout.is_company_default = bool(layout.id) and layout.company_id.om_report_layout_id == layout

    def _inverse_is_company_default(self):
        for layout in self:
            if layout.is_company_default:
                layout.company_id.sudo().om_report_layout_id = layout
            elif layout.company_id.om_report_layout_id == layout:
                layout.company_id.sudo().om_report_layout_id = False

    def _om_reports(self):
        """Reports whose layout is this one, in the company of the layout."""
        self.ensure_one()
        if not self.id:
            return self.env['ir.actions.report']
        return self.env['ir.actions.report'].sudo().with_company(self.company_id).search(
            [('om_report_layout_id', '=', self.id)])

    def _compute_report_ids(self):
        for layout in self:
            reports = layout._om_reports()
            layout.report_ids = reports.with_env(self.env)
            layout.report_count = len(reports)

    def _inverse_report_ids(self):
        for layout in self:
            current = layout._om_reports()
            wanted = layout.report_ids.sudo().with_company(layout.company_id)
            (current - wanted).with_company(layout.company_id).write({'om_report_layout_id': False})
            (wanted - current).write({'om_report_layout_id': layout.id})

    def action_view_reports(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Reports printed with %s', self.display_name),
            'res_model': 'ir.actions.report',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self._om_reports().ids)],
            'context': {'allowed_company_ids': [self.company_id.id, *self.env.companies.ids]},
        }

    @api.model
    def _selection_preview_models(self):
        models_ = self.env['ir.actions.report'].sudo().search(
            [('report_type', 'like', 'qweb-pdf'), ('model', '!=', False)]).mapped('model')
        names = self.env['ir.model'].sudo().search([('model', 'in', models_)])
        return [(m.model, m.name) for m in names if m.model in self.env]

    @api.depends('placeholder_root', 'preview_report_id', 'preview_record')
    def _compute_placeholder_model(self):
        for layout in self:
            root = layout.placeholder_root
            if root == 'company':
                layout.placeholder_model = 'res.company'
            elif root == 'user':
                layout.placeholder_model = 'res.users'
            elif root == 'object':
                layout.placeholder_model = layout._om_preview_target()[1]._name
            else:
                layout.placeholder_model = False

    @api.depends('placeholder_root', 'placeholder_path', 'placeholder_special')
    def _compute_placeholder_token(self):
        for layout in self:
            if layout.placeholder_root == 'special':
                key = layout.placeholder_special
            elif layout.placeholder_path:
                key = f'{layout.placeholder_root}.{layout.placeholder_path}'
            else:
                key = False
            layout.placeholder_token = key and '{{%s}}' % key

    @api.model
    def _om_short_record(self, records, lines=None):
        """A recent document with few lines (but some), so that the preview shows a whole document."""
        if lines is None:
            names = ('invoice_line_ids', 'order_line', 'move_ids', 'line_ids')
            lines = next((name for name in names if name in records._fields), None)
        if not records or not lines or lines not in records._fields:
            return records[:1]
        return min(records, key=lambda r: (len(r[lines]) or 1000, -r.id))

    @api.onchange('preview_report_id')
    def _onchange_preview_report_id(self):
        report = self.preview_report_id
        if report and (not self.preview_record or self.preview_record._name != report.model):
            record = self._om_short_record(self.env[report.model].search([], limit=20, order='id desc')) \
                if report.model in self.env else False
            self.preview_record = record and f'{record._name},{record.id}' or False

    @api.constrains('header_mode', 'header_image', 'footer_mode', 'footer_image', 'background_type',
                    'background_image', 'background_pdf')
    def _check_images(self):
        for layout in self:
            if layout.background_type == 'pdf' and layout.background_pdf:
                layout._om_background_pdf_page()

    # ------------------------------------------------------------------
    # CRUD: own paper format
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        layouts = super().create(vals_list)
        layouts._om_sync_paperformat()
        return layouts

    def write(self, vals):
        res = super().write(vals)
        if set(vals) & self._om_paperformat_fields():
            self._om_sync_paperformat()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_default_in_use(self):
        for layout in self:
            company = layout.company_id
            if company.om_report_layout_id == layout and company._om_uses_designed_layout():
                raise UserError(self.env._(
                    'The layout %(layout)s is the default of %(company)s, which prints with the designed '
                    'layout: choose another default layout or another document layout first.',
                    layout=layout.display_name, company=company.display_name))

    def unlink(self):
        paperformats = self.paperformat_id
        res = super().unlink()
        paperformats._om_unlink_if_unused()
        return res

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if not default or 'name' not in default:
            for layout, vals in zip(self, vals_list, strict=True):
                vals['name'] = self.env._('%s (copy)', layout.name)
        return vals_list

    @api.model
    def _om_paperformat_fields(self):
        return {'header_height', 'footer_height', 'header_gap', 'footer_gap', 'paper_format', 'orientation',
                'name', 'header_mode', 'footer_mode'}

    def _om_margins(self):
        """Paper format margins: the header and the footer sit in the top and bottom margins, the
        body starts under the header band plus its space and ends above the footer band. The
        report header document has no height of its own: it starts at margin_top - header_spacing,
        so the two are equal to start it at the top of the sheet."""
        self.ensure_one()
        header = math.ceil(self.header_height or 0)
        footer = math.ceil(self.footer_height or 0)
        return {
            'margin_top': header + self.header_gap,
            'header_spacing': header + self.header_gap,
            'margin_bottom': footer + self.footer_gap,
            'margin_left': 0,
            'margin_right': 0,
            'header_line': False,
            'css_margins': False,
        }

    def _om_paperformat_values(self, base=None):
        self.ensure_one()
        vals = {
            'name': self.env._('Report layout: %s', self.name),
            'format': self.paper_format,
            'orientation': self.orientation,
            'page_height': 0,
            'page_width': 0,
            'dpi': 90,
            'default': False,
        }
        if base:
            vals.update({
                'format': base.format, 'orientation': base.orientation, 'page_height': base.page_height,
                'page_width': base.page_width, 'dpi': base.dpi, 'disable_shrinking': base.disable_shrinking,
            })
        vals.update(self._om_margins())
        return vals

    def _om_sync_paperformat(self):
        Paperformat = self.env['report.paperformat'].sudo()
        for layout in self:
            vals = layout._om_paperformat_values()
            if layout.paperformat_id:
                layout.paperformat_id.sudo().write(vals)
            else:
                layout.sudo().paperformat_id = Paperformat.create(vals)

    def _om_unlink_paperformats(self):
        paperformats = self.sudo().paperformat_id
        self.sudo().write({'paperformat_id': False})
        paperformats._om_unlink_if_unused()

    def _om_paperformat_for(self, report):
        """The paper format to print `report` with this layout: the report's own paper format (size,
        orientation) with the margins of the layout, else the layout's own paper format."""
        self.ensure_one()
        own = report.paperformat_id if report else False
        if own:
            return self.env['report.paperformat'].new(self._om_paperformat_values(base=own))
        if not self.paperformat_id:
            self._om_sync_paperformat()
        return self.paperformat_id

    # ------------------------------------------------------------------
    # which layout prints
    # ------------------------------------------------------------------

    @api.model
    def _om_real_company(self, company):
        if company and company._name != 'res.company' and 'company_id' in company:
            company = company.company_id
        return company if company and company._name == 'res.company' else self.env.company

    @api.model
    def _om_layout_for(self, company, record=None, report=None, internal=False):
        """Layout printing `record` with `report`, first match:

        1. a condition of a layout that the record matches (in sequence, for the report when restricted),
        2. the layout set on the report,
        3. the default layout of the company, when the company prints with the designed layout.

        Empty when none applies: the Odoo layout of the company prints."""
        company = self._om_real_company(company).sudo()
        record = record if isinstance(record, models.BaseModel) and len(record) == 1 else None
        report = report if isinstance(report, models.BaseModel) and report._name == 'ir.actions.report' and report.id \
            else None
        layout = self.env['om.report.layout.rule'].sudo()._om_match(company, record, report)
        if not layout and report:
            on_report = report.sudo().with_company(company).om_report_layout_id
            if on_report.active and on_report.company_id == company:
                layout = on_report
        if not layout and company._om_uses_designed_layout():
            layout = company.om_report_layout_id
        if internal and not layout.apply_internal:
            return self.browse()
        return layout.sudo()

    @api.model
    def _om_external_layout_key(self, company, record=None, report=None, forced=None):
        """Key of the template printing the frame of an external report."""
        if forced or self._om_layout_for(company, record, report):
            return DESIGNED_VIEW
        return company.external_report_layout_id.sudo().key

    @api.model
    def _om_internal_for(self, company, record=None, report=None):
        """Layout of an internal report: only for layouts with the option, else empty."""
        company = self._om_real_company(company)
        if company.sudo().external_report_layout_id.key != DESIGNED_VIEW:
            return self.browse()
        return self._om_layout_for(company, record, report, internal=True)

    # ------------------------------------------------------------------
    # rendering helpers, called by the QWeb templates
    # ------------------------------------------------------------------

    def _om_uses_odoo_style(self):
        return 'odoo' in (self.header_mode, self.footer_mode)

    def _om_odoo_style_key(self):
        view = self.odoo_style_view_id.sudo()
        if view.key and view.key != DESIGNED_VIEW:
            return view.key
        return 'web.external_layout_standard'

    @api.model
    def _om_split_frame(self, html):
        """Split the HTML printed by an Odoo layout into its header, body and footer."""
        parts = {'header': Markup(), 'body': Markup(), 'footer': Markup()}
        if not html:
            return parts
        root = lxml.html.fragment_fromstring(str(html), create_parent='div')
        match = "//div[contains(concat(' ', normalize-space(@class), ' '), ' %s ')]"
        for kind in ('header', 'footer'):
            nodes = root.xpath(match % kind)
            if nodes:
                node = nodes[0]
                node.getparent().remove(node)
                # our band is the header/footer of the PDF engine: the Odoo one is only its content
                classes = [c for c in (node.get('class') or '').split() if c != kind]
                node.set('class', ' '.join([*classes, f'om_rl_odoo_{kind}']))
                # the HTML Odoo's own layout template rendered: serialized back as it was printed
                parts[kind] = Markup(''.join([etree.tostring(node, encoding='unicode', method='html')]))
        body = [escape(root.text or '')] + [etree.tostring(c, encoding='unicode', method='html') for c in root]
        parts['body'] = Markup(''.join(body))
        return parts

    def _om_for_report(self, report=None):
        """The layout with the report being printed in its context (for its paper format)."""
        if report and report._name == 'ir.actions.report' and report.id:
            return self.with_context(om_rl_report_id=report.id)
        return self

    def _om_scale(self):
        """CSS millimetres per printed millimetre. wkhtmltopdf zooms the page by 96 / dpi and, unless
        smart shrinking is disabled, lays it out 1.25 times wider and shrinks it to the paper."""
        report = self.env['ir.actions.report'].browse(self.env.context.get('om_rl_report_id')).sudo().exists()
        paperformat = self._om_paperformat_for(report) if self.id else self.env['report.paperformat']
        dpi = paperformat.dpi or 90
        shrink = 1 if paperformat.disable_shrinking else 1.25
        return dpi / 96.0 * shrink

    def _om_scale_for(self, report_type):
        return self._om_scale() if report_type == 'pdf' else 1

    def _om_mm(self, value, report_type='pdf'):
        return f'{round((value or 0) * self._om_scale_for(report_type), 2)}mm'

    def _om_band_style(self, kind, report_type='pdf'):
        """Inline style of the header or footer band."""
        self.ensure_one()
        height = self.header_height if kind == 'header' else self.footer_height
        style = [f'height: {self._om_mm(height, report_type)}', 'position: relative', 'overflow: hidden',
                 f'font-size: {round((self.font_size or 9) * self._om_scale_for(report_type), 2)}pt',
                 'line-height: 1.3']
        color = self._om_color(f'{kind}_text_color') or self._om_color('text_color')
        if color:
            style.append(f'color: {color}')
        background = self._om_color(f'{kind}_bg_color')
        if background:
            style.append(f'background-color: {background}')
        if self.font_family in FONT_STACKS:
            style.append(f'font-family: {FONT_STACKS[self.font_family]}')
        return '; '.join(style)

    def _om_body_class(self):
        """Class of the body of a document printed with this layout (with a leading space)."""
        return f' om_rl_body_{self._om_marker_id() or "preview"}'

    def _om_body_css(self, company):
        """Font, colours and table colours of the body, when the layout sets them (else the company ones
        of Document Layout apply, as in Odoo)."""
        self.ensure_one()
        company = self._om_real_company(company).sudo()
        if not (self.body_font != 'default' or self.body_primary_color or self.body_secondary_color
                or self.table_style):
            return ''
        scope = f'.om_rl_body_{self._om_marker_id() or "preview"}'
        rules = []
        if self.body_font in FONT_STACKS:
            rules.append(f'{scope} {{ font-family: {FONT_STACKS[self.body_font]} !important; }}')
        if not (self.body_primary_color or self.body_secondary_color or self.table_style):
            return '\n'.join(rules)
        primary = _hex_color(self.body_primary_color) or _hex_color(company.primary_color) or '#212529'
        secondary = _hex_color(self.body_secondary_color) or _hex_color(company.secondary_color) or '#212529'
        tables = self.table_style or company.report_tables_id
        rules += [
            f'{scope} h2, {scope} .o_total strong, {scope} .o_company_tagline {{ color: {primary} !important; }}',
            f'{scope} #informations strong {{ color: {secondary} !important; }}',
        ]
        if tables == 'boxed':
            rules.append(f'{scope} #total .o_total td {{ background-color: {primary} !important; }}')
            rules.append(f'{scope} #total .o_total td strong {{ color: {_contrast(primary)} !important; }}')
        elif tables == 'bold':
            rules.append(f'{scope} th {{ color: {primary} !important; border-color: {primary} !important; }}')
            rules.append(f'{scope} td, {scope} table {{ border-color: {_mix_white(primary, 0.4)} !important; }}')
        elif tables == 'striped':
            rules.append(f'{scope} table:not(.o_ignore_layout_styling) th {{ color: {secondary} !important; }}')
            rules.append(f'{scope} table:not(.o_ignore_layout_styling) tbody tr:nth-child(odd) td, '
                         f'{scope} .o_total_table tr:nth-child(odd) td '
                         f'{{ background-color: {_mix_white(secondary, 0.9)} !important; }}')
        elif tables == 'bubble':
            rules.append(f'{scope} #informations {{ border-color: {secondary} !important; '
                         f'background-color: {_mix_white(secondary, 0.92)} !important; }}')
            rules.append(f'{scope} thead th, {scope} #total .o_total td {{ background-color: {primary} !important; '
                         f'color: {_contrast(primary)} !important; }}')
        elif tables == 'column':
            rules.append(f'{scope} table:not(.o_ignore_layout_styling) th {{ background-color: {secondary} !important; '
                         f'color: {_contrast(secondary)} !important; }}')
            rules.append(f'{scope} #informations > div.col {{ border-color: {secondary} !important; }}')
        return '\n'.join(rules)

    @api.model
    def _om_table_classes(self, tables):
        """Classes of the body for a table design (the same as Odoo's)."""
        return {
            'light': 'o_report_layout_standard o_table_standard',
            'bold': 'o_report_layout_bold o_table_bold',
            'boxed': 'o_report_layout_boxed o_table_boxed',
            'striped': 'o_report_layout_striped o_table_striped',
            'bubble': 'o_report_layout_bubble o_table_boxed-rounded',
            'column': 'o_report_layout_column o_table_column',
            'compact': 'o_report_layout_compact o_table_compact',
        }.get(tables, '')

    def action_use_logo_colors(self):
        """Accent, primary and secondary colours from the logo of the company, as Document Layout does."""
        for layout in self:
            primary, secondary = self.env['base.document.layout'].extract_image_primary_secondary_colors(
                layout.company_id.logo)
            if not primary:
                raise UserError(self.env._('The company has no logo with colours to use.'))
            layout.write({'accent_color': primary, 'body_primary_color': primary,
                          'body_secondary_color': secondary or primary})
        return True

    def _om_color(self, field_name):
        """A colour field, only when it is a colour (it is written in the style of the bands)."""
        value = self[field_name]
        return value if value and COLOR_RE.fullmatch(value) else False

    def _om_line_style(self, kind, report_type='pdf'):
        """Line under the header or above the footer."""
        color = self._om_color('line_color') or '#999999'
        width = round(max(0.1, min(self.line_width or 1, 20)), 2)
        edge = 'bottom' if kind == 'header' else 'top'
        return (f'position: absolute; left: {self._om_mm(self.margin_left, report_type)}; '
                f'right: {self._om_mm(self.margin_right, report_type)}; {edge}: 0; '
                f'border-top: {width}px solid {color};')

    def _om_accent_style(self, kind, report_type='pdf'):
        """Style of the accent bar of a band, or False when the band has none."""
        bar = self.accent_bar
        color = self._om_color('accent_color')
        if not color or bar == 'none':
            return False
        size = self._om_mm(self.accent_width or 3, report_type)
        if bar == 'left':
            return f'position: absolute; left: 0; top: 0; bottom: 0; width: {size}; background-color: {color};'
        if kind == 'header' and bar in ('top', 'both'):
            return f'position: absolute; left: 0; right: 0; top: 0; height: {size}; background-color: {color};'
        if kind == 'footer' and bar in ('bottom', 'both'):
            return f'position: absolute; left: 0; right: 0; bottom: 0; height: {size}; background-color: {color};'
        return False

    def _om_pad_style(self, report_type='pdf'):
        return (f'padding-left: {self._om_mm(self.margin_left, report_type)}; '
                f'padding-right: {self._om_mm(self.margin_right, report_type)}')

    def _om_image_style(self, kind, fit, report_type='pdf'):
        height = self._om_mm(self.header_height if kind == 'header' else self.footer_height, report_type)
        if fit == 'stretch':
            return f'width: 100%; height: {height}'
        if fit == 'fit':
            return f'max-width: 100%; max-height: {height}'
        return f'width: 100%; max-height: {height}'

    def _om_image_uri(self, field_name):
        value = self[field_name]
        return image_data_uri(value) if value else False

    def _om_columns(self, kind):
        """The non-empty HTML columns of a designed band, as (field name, alignment)."""
        cols = []
        for pos in ('left', 'center', 'right'):
            name = f'{kind}_html_{pos}'
            if not is_html_empty(self[name]):
                cols.append((name, pos))
        return cols

    def _om_page_number_markup(self, report_type='pdf'):
        """The page number text with the page placeholders of the PDF engine."""
        self.ensure_one()
        texts = {
            'page_of': self.env._('Page {page} of {total}'),
            'slash': '{page} / {total}',
            'page': self.env._('Page {page}'),
            'dash': '- {page} -',
        }
        text = texts.get(self.page_number_format) or self.page_number_text or '{page}'
        page = self._om_page_markup('page', report_type)
        total = self._om_page_markup('topage', report_type)
        out = Markup()
        for i, chunk in enumerate(re.split(r'(\{page\}|\{total\})', text)):
            if i % 2:
                out += page if chunk == '{page}' else total
            else:
                out += escape(chunk)
        return out

    @api.model
    def _om_page_markup(self, key, report_type='pdf'):
        """Page number or number of pages: filled in by the PDF engine, or by the designer preview."""
        if report_type == 'pdf':
            return Markup('<span class="%s">1</span>') % key
        return Markup('<span data-om-rl-%s="1">1</span>') % key

    def _om_page_number_style(self, report_type='pdf'):
        align = self.page_number_position.split('_')[1]
        vertical = 'bottom: 0' if self.page_number_position.startswith('footer') else 'top: 0'
        pad = self._om_pad_style(report_type)
        return f'position: absolute; left: 0; right: 0; {vertical}; text-align: {align}; {pad}'

    def _om_render_html(self, field_name, record=None, company=None, report_type='pdf'):
        """HTML of a header/footer field with its placeholders replaced by escaped values.

        Placeholders are dotted field paths from a fixed root (object, company, user) or a few named
        values. Only fields the printing user may read are printed; nothing is evaluated."""
        html = self[field_name]
        if is_html_empty(html):
            return Markup()
        record = record if isinstance(record, models.BaseModel) and len(record) == 1 else None
        company = self._om_real_company(company)
        cache = {}

        def value(key):
            if key not in cache:
                cache[key] = self._om_placeholder_value(key, record, company, report_type)
            return str(cache[key])

        # the sanitized HTML of the field between the placeholders, each placeholder an escaped value
        pieces = PLACEHOLDER_RE.split(str(html))
        parts = [value(piece) if i % 2 else piece for i, piece in enumerate(pieces)]
        return Markup(''.join(parts))

    def _om_placeholder_value(self, key, record, company, report_type):
        special = self._om_special_value(key, company, report_type, record)
        if special is not None:
            return special
        root, _dot, path = key.partition('.')
        if root not in PLACEHOLDER_ROOTS or not path:
            return ''
        if root == 'object':
            start = record
            if start is None:
                return escape(f'[{key}]') if report_type != 'pdf' else ''
        elif root == 'company':
            start = company
        else:
            start = self.env.user
        try:
            return escape(self._om_field_text(start, path.split('.'), trusted_root=root == 'object'))
        except Exception:  # a placeholder never breaks the print
            _logger.info('Report layout placeholder %s could not be printed', key, exc_info=True)
            return ''

    def _om_special_value(self, key, company, report_type, record=None):
        if key == 'company_logo':
            if not company.logo:
                return Markup()
            return Markup('<img src="%s" alt="Logo" style="max-height: %s; max-width: %s;"/>') % (
                image_data_uri(company.logo), self._om_mm(20, report_type), self._om_mm(60, report_type))
        if key in ('print_date', 'print_datetime'):
            now = fields.Datetime.now()
            if key == 'print_date':
                return escape(format_date(self.env, fields.Datetime.context_timestamp(self, now)))
            return escape(format_datetime(self.env, now, tz=self.env.user.tz or 'UTC'))
        if key in ('page', 'topage'):
            return self._om_page_markup(key, report_type)
        if key in ('qr_document', 'qr_website'):
            return self._om_qr_markup(key, company, report_type, record)
        if key in COMPANY_TEXTS:
            return self._om_company_text(company, key)
        return None

    def _om_company_text(self, company, key):
        """A text the company wrote in Document Layout: HTML fields of the company, sanitized when they
        are saved, printed as Odoo prints them in its own layouts. Company details fall back to the
        address of the company, like in Odoo's layouts."""
        company = company.sudo()
        value = company[COMPANY_TEXTS[key]]
        if key == 'company_details' and is_html_empty(value):
            lines = (company.partner_id.contact_address or company.name or '').split('\n')
            return Markup('<br/>').join(escape(line) for line in lines if line.strip())
        if is_html_empty(value):
            return Markup()
        # sanitized by the field on save; sanitized again here so that the band never holds a script
        return Markup(html_sanitize(value))

    def _om_qr_markup(self, key, company, report_type, record=None):
        """QR code image of the printed document reference or of the company website."""
        if key == 'qr_document':
            value = record.display_name if record else ''
        else:
            value = company.website or ''
        if not value:
            return Markup()
        size = self._om_mm(16, report_type)
        try:
            png = self.env['ir.actions.report'].barcode('QR', value, width=240, height=240, quiet=0)
        except Exception as e:  # a QR code never breaks the print: an empty box instead, said once
            if not _QR_PROBLEM:
                _QR_PROBLEM.append(True)
                _logger.warning('Report layout: QR codes cannot be drawn on this server (%s); an empty box is '
                                'printed instead.', e)
            return Markup('<span style="display: inline-block; width: %s; height: %s; border: 1px dashed #999;">'
                          '</span>') % (size, size)
        return Markup('<img src="%s" alt="QR" style="width: %s; height: %s;"/>') % (
            image_data_uri(base64.b64encode(png)), size, size)

    def _om_field_text(self, record, path, trusted_root=False):
        """Text of a dotted field path, walked with the access rights of the printing user: the
        fields must be readable by them; related records too (the printed document itself is
        already shown, so its record access is not checked again)."""
        user_env = record.env(su=False)
        for index, name in enumerate(path):
            field = record._fields.get(name)
            if not field or field.type not in PRINTABLE_TYPES:
                return ''
            checked = record.with_env(user_env)
            if not checked._has_field_access(field, 'read'):
                return ''
            if (index or not trusted_root) and not checked.has_access('read'):
                return ''
            last = index == len(path) - 1
            if not last and field.type != 'many2one':
                return ''
            value = record[name]
            if last:
                return self._om_format_value(record, field, value)
            if not value:
                return ''
            record = value
        return ''

    def _om_format_value(self, record, field, value):
        env = record.env
        ftype = field.type
        if ftype in ('many2one', 'many2many', 'one2many'):
            readable = value.with_env(value.env(su=False))._filtered_access('read') if value else value
            return ', '.join(r.display_name or '' for r in readable)
        if ftype == 'boolean':
            return self.env._('Yes') if value else self.env._('No')
        if value is False or value is None:
            return ''
        if ftype == 'selection':
            return dict(field._description_selection(env)).get(value, value)
        if ftype == 'date':
            return format_date(env, value)
        if ftype == 'datetime':
            return format_datetime(env, value, tz=env.user.tz or 'UTC')
        if ftype == 'monetary':
            currency = record[field.get_currency_field(record)] if field.get_currency_field(record) else False
            return format_amount(env, value, currency) if currency else formatLang(env, value)
        if ftype == 'float':
            return formatLang(env, value, digits=field.get_digits(env)[1] if field.get_digits(env) else 2)
        return str(value)

    def _om_has_html(self, field_name):
        return not is_html_empty(self[field_name])

    def _om_marker_id(self):
        return self.id if isinstance(self.id, int) else False

    def _om_page_script(self):
        return PAGE_SCRIPT

    def _om_watermarks_for(self, record):
        """Watermarks whose condition matches the printed record."""
        record = record if isinstance(record, models.BaseModel) and len(record) == 1 else None
        return self.watermark_ids.filtered(lambda w: w._om_matches(record))

    # ------------------------------------------------------------------
    # PDF: background page and watermark
    # ------------------------------------------------------------------

    def _om_needs_stamp(self, record):
        self.ensure_one()
        return self.background_type != 'none' or bool(self._om_watermarks_for(record))

    def _om_background_pdf_page(self):
        content = self.background_pdf.content
        try:
            if not content.lstrip()[:5] == b'%PDF-':
                raise ValueError('not a PDF')
            return first_page(content)
        except Exception as e:
            raise ValidationError(self.env._('The background file is not a readable PDF.')) from e

    def _om_stamp_pdf(self, pdf_bytes, record=None):
        """Put the background under the pages and the watermarks of `record` over them."""
        self.ensure_one()
        background = False
        if self.background_type == 'pdf' and self.background_pdf:
            background = ('pdf', self.background_pdf.content)
        elif self.background_type == 'image' and self.background_image:
            background = ('image', self.background_image.content)
        marks = [w._om_stamp_values() for w in self._om_watermarks_for(record)]
        if not background and not marks:
            return pdf_bytes
        return stamp_pdf(pdf_bytes, background=background, first_only=self.background_pages == 'first',
                         watermarks=marks)

    # ------------------------------------------------------------------
    # designer
    # ------------------------------------------------------------------

    def _om_preview_target(self):
        """Report and record of the preview: the chosen ones, else a short recent invoice, quotation,
        delivery slip or purchase order, else the company sample."""
        report = self.preview_report_id
        record = self.preview_record or False
        if report and record and record._name == report.model:
            return report, record
        samples = [
            ('account.account_invoices', [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')],
             'invoice_line_ids'),
            ('sale.action_report_saleorder', [], 'order_line'),
            ('stock.action_report_delivery', [], 'move_ids'),
            ('purchase.action_report_purchase_order', [], 'order_line'),
        ]
        company = self.company_id or self.env.company
        for xml_id, domain, lines in samples:
            report = self.env.ref(xml_id, raise_if_not_found=False)
            if report and report.model in self.env:
                Model = self.env[report.model]
                if 'company_id' in Model._fields:
                    domain = [*domain, ('company_id', '=', company.id)]
                record = self._om_short_record(Model.search(domain, limit=20, order='id desc'), lines)
                if record:
                    return report.sudo(), record
        return self.env.ref('web.action_report_externalpreview').sudo(), self.company_id or self.env.company

    @api.depends(lambda self: [f for f in EXPORT_FIELDS if f != 'name'] + [
        'preview_report_id', 'preview_record', 'watermark_ids', 'watermark_ids.text', 'watermark_ids.domain',
        'watermark_ids.color', 'watermark_ids.opacity', 'watermark_ids.angle', 'watermark_ids.size',
        'watermark_ids.model_id', 'odoo_style_view_id', 'company_id'])
    def _compute_preview_html(self):
        for layout in self:
            layout.preview_html = layout._om_preview_html()

    def _om_preview_html(self):
        """HTML of the preview document printed with this layout (also for a layout in memory)."""
        self.ensure_one()
        try:
            report, record = self._om_preview_target()
            html = self.env['ir.actions.report'].with_company(self.company_id or self.env.company)\
                ._render_qweb_html(report.id, record.ids, data={'om_rl_force_layout': self})[0]
            return html.decode() if isinstance(html, bytes) else html
        except Exception:  # the preview must never block the form or the gallery
            _logger.info('Report layout preview failed for %s', self.display_name, exc_info=True)
            return False

    # ------------------------------------------------------------------
    # gallery of designs (files of the module, never records)
    # ------------------------------------------------------------------

    @api.model
    def om_gallery_designs(self):
        """The designs of the gallery, without their values."""
        return [{k: design[k] for k in ('key', 'name', 'description', 'tags')} for design in load_designs(self)]

    @api.model
    def _om_design_values(self, key):
        """Values of a new layout from a design; 'blank' is a layout with the default values."""
        if key == 'blank':
            return {}
        values = design_values(self, key)
        if values is None:
            raise UserError(self.env._('This design does not exist anymore.'))
        return values

    @api.model
    def om_gallery_previews(self, keys):
        """Preview HTML of designs, rendered from their values in memory: no layout is created. The
        HTML is kept per process, as long as the design file, the sample document, the company, the
        language, the user and the installed modules do not change."""
        self.check_access('create')
        report, record = self.new({'company_id': self.env.company.id})._om_preview_target()
        company = self.env.company
        base = (self.env.cr.dbname, self.env.registry.registry_sequence, self.env.uid, self.env.lang,
                company.id, str(company.write_date), report.id, record._name, record.id,
                str(record.write_date) if 'write_date' in record._fields else '')
        result = {}
        for key in keys or []:
            try:
                values = self._om_design_values(key)
            except UserError:
                result[key] = False
                continue
            cache_key = (*base, key, design_mtime(key))
            html = _GALLERY_CACHE.get(cache_key)
            if html is None:
                html = self.new({**values, 'company_id': company.id})._om_preview_html()
                if html:
                    _GALLERY_CACHE[cache_key] = html
                    while len(_GALLERY_CACHE) > _GALLERY_CACHE_SIZE:
                        _GALLERY_CACHE.popitem(last=False)
            else:
                _GALLERY_CACHE.move_to_end(cache_key)
            result[key] = html
        return result

    @api.model
    def _om_create_from_design(self, key, name=None, company=None):
        values = self._om_design_values(key)
        if not name:
            design = next((d for d in load_designs(self) if d['key'] == key), None)
            name = design['name'] if design else self.env._('New layout')
        return self.create({**values, 'name': name, 'company_id': (company or self.env.company).id})

    @api.model
    def om_gallery_use(self, key):
        """New layout from a design (or a blank one), opened in the designer."""
        layout = self._om_create_from_design(key)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Report Layout'),
            'res_model': self._name,
            'res_id': layout.id,
            'view_mode': 'form',
            'views': [[False, 'form']],
            'target': 'current',
        }

    @api.model
    def _om_create_demo_layouts(self, keys, company=None):
        """Layouts from some designs, to see them in a demo database. Names already used are skipped;
        the company keeps printing with its own layout."""
        if isinstance(company, int):
            company = self.env['res.company'].browse(company)
        company = company or self.env.company
        designs = {d['key']: d for d in load_designs(self)}
        existing = set(self.with_context(active_test=False).search([('company_id', '=', company.id)]).mapped('name'))
        created = self.browse()
        for key in keys:
            design = designs.get(key)
            if not design or design['name'] in existing:
                continue
            created |= self._om_create_from_design(key, name=design['name'], company=company)
            existing.add(design['name'])
        return created

    @api.model
    def _om_create_demo_examples(self, company=None):
        """Demo examples of a condition (sales orders of customers in India) and of a report layout
        (delivery slips), when those apps are installed. The company default is not changed."""
        if isinstance(company, int):
            company = self.env['res.company'].browse(company)
        company = company or self.env.company
        layouts = self.search([('company_id', '=', company.id)])
        by_name = {layout.name: layout for layout in layouts}
        india = self.env.ref('base.in', raise_if_not_found=False)
        sale_model = self.env['ir.model']._get('sale.order')
        target = by_name.get('Corporate')
        if india and sale_model and target and not target.rule_ids:
            target.rule_ids = [fields.Command.create({
                'model_id': sale_model.id,
                'domain': repr([('partner_id.country_id.code', '=', 'IN')]),
            })]
        delivery = self.env.ref('stock.action_report_delivery', raise_if_not_found=False)
        target = by_name.get('Minimal')
        if delivery and target and not delivery.with_company(company).om_report_layout_id:
            delivery.with_company(company).om_report_layout_id = target

    def action_print_test_pdf(self):
        """The exact PDF of the preview document printed with this layout."""
        self.ensure_one()
        report, record = self._om_preview_target()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/om_report_layout/test_pdf/{self.id}?report_id={report.id}&res_id={record.id}',
            'target': 'new',
        }

    def action_set_company_default(self):
        """Make this layout the company default and print the company's documents with it."""
        for layout in self:
            company = layout.company_id.sudo()
            company.om_report_layout_id = layout
            company.external_report_layout_id = self.env.ref(DESIGNED_VIEW)
        return True

    def action_export(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/om_report_layout/export/{self.id}',
            'target': 'download',
        }

    def _om_export_data(self):
        self.ensure_one()
        data = {'format': 'om_report_layout', 'version': 1, 'values': {}, 'watermarks': []}
        for name in EXPORT_FIELDS:
            value = self[name]
            if name in BINARY_EXPORT_FIELDS:
                value = value.to_base64() if value else False
            elif isinstance(value, Markup):
                value = str(value)
            data['values'][name] = value
        data['values']['odoo_style'] = self.odoo_style_view_id.key or False
        for mark in self.watermark_ids:
            data['watermarks'].append(mark._om_export_data())
        return data

    @api.model
    def _om_import_data(self, data, company=None):
        if not isinstance(data, dict) or data.get('format') != 'om_report_layout':
            raise UserError(self.env._('This file is not a report layout exported from the Report Layout Designer.'))
        values = data.get('values') or {}
        vals = {name: values[name] for name in EXPORT_FIELDS if name in values}
        style = values.get('odoo_style')
        view = style and self.env['ir.ui.view'].sudo().search([('key', '=', style), ('type', '=', 'qweb')], limit=1)
        vals['odoo_style_view_id'] = view.id if view else False
        vals['company_id'] = (company or self.env.company).id
        vals['watermark_ids'] = [
            fields.Command.create(vals_w) for vals_w in
            (self.env['om.report.layout.watermark']._om_import_values(w) for w in data.get('watermarks') or [])
            if vals_w
        ]
        return self.create(vals)

    @api.model
    def _om_parse_import_file(self, content):
        try:
            return json.loads(content)
        except (ValueError, UnicodeDecodeError) as e:
            raise UserError(self.env._('This file is not a report layout exported from the Report Layout Designer.')) \
                from e
