import base64
import io
import json
import re
from unittest.mock import patch

from markupsafe import Markup, escape
from PIL import Image
from psycopg2 import IntegrityError
from reportlab.pdfgen import canvas

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, HttpCase, new_test_user, tagged
from odoo.tools import mute_logger
from odoo.tools.pdf import PdfFileReader

from odoo.addons.om_report_layout import uninstall_hook
from odoo.addons.om_report_layout.models import designs as designs_module
from odoo.addons.om_report_layout.models import om_report_layout as layout_module

PARTNER_REPORT = """
<t t-name="om_report_layout.test_partner_report">
    <t t-call="web.html_container">
        <t t-foreach="docs" t-as="o">
            <t t-call="web.external_layout">
                <div class="page">
                    <h3 t-out="o.name"/>
                    <t t-foreach="range(o.color * 45)" t-as="i"><p>Body line <t t-out="i"/></p></t>
                </div>
            </t>
        </t>
    </t>
</t>
"""

INTERNAL_REPORT = """
<t t-name="om_report_layout.test_partner_internal">
    <t t-call="web.html_container">
        <t t-foreach="docs" t-as="o">
            <t t-call="web.internal_layout">
                <div class="page"><h3 t-out="o.name"/></div>
            </t>
        </t>
    </t>
</t>
"""


CMAP_RANGE_RE = re.compile(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)')
CMAP_CHAR_RE = re.compile(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>')
TEXT_OP_RE = re.compile(rb'/([^\s/]+)\s+[\d.]+\s+Tf|<([0-9A-Fa-f]*)>\s*Tj|\b(ET)\b')


def _unicode(hex_value):
    return bytes.fromhex(hex_value.decode()).decode('utf-16-be', errors='ignore')


def _to_unicode_map(font):
    """{glyph code: text} from the ToUnicode map of a font (bfchar and bfrange)."""
    font = font.getObject()
    if '/ToUnicode' not in font:
        return {}
    data = font['/ToUnicode'].getObject().getData()
    mapping = {}
    for block in re.findall(rb'beginbfrange(.*?)endbfrange', data, re.S):
        for start, end, target in CMAP_RANGE_RE.findall(block):
            first, last = int(start, 16), int(end, 16)
            if target.startswith(b'['):
                for offset, value in enumerate(re.findall(rb'<([0-9A-Fa-f]+)>', target)):
                    mapping[first + offset] = _unicode(value)
            else:
                base = int(target[1:-1], 16)
                for code in range(first, last + 1):
                    mapping[code] = chr(base + code - first)
    for block in re.findall(rb'beginbfchar(.*?)endbfchar', data, re.S):
        for code, value in CMAP_CHAR_RE.findall(block):
            mapping[int(code, 16)] = _unicode(value)
    return mapping


def _page_text(page):
    """Text of a PDF page: the text extraction of the PDF library when it has one that reads the
    fonts of the PDF engine, else its text of the simple fonts and the glyphs of the page decoded with
    the ToUnicode maps."""
    if hasattr(page, 'extract_text'):
        return page.extract_text() or ''
    fonts = {name[1:]: _to_unicode_map(font) for name, font in page['/Resources'].getObject().get('/Font', {}).items()}
    contents = page.getContents()
    if hasattr(contents, 'getData'):
        data = contents.getData()
    else:
        data = b'\n'.join(part.getObject().getData() for part in contents or [])
    mapping, out = {}, [page.extractText() or '', ' ']
    for font, glyphs, end in TEXT_OP_RE.findall(data):
        if font:
            mapping = fonts.get(font.decode(), {})
        elif end:
            out.append(' ')
        else:
            out += [mapping.get(int(glyphs[i:i + 4], 16), '') for i in range(0, len(glyphs), 4)]
    return ''.join(out)


def _png(color=(40, 20, 80)):
    stream = io.BytesIO()
    Image.new('RGB', (600, 100), color).save(stream, 'PNG')
    return base64.b64encode(stream.getvalue()).decode()


@tagged('post_install', '-at_install')
class TestReportLayout(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # QR codes without the QR backend of the server: a 1x1 PNG
        png = io.BytesIO()
        Image.new('RGB', (1, 1), 'white').save(png, 'PNG')
        cls.startClassPatcher(patch.object(
            type(cls.env['ir.actions.report']), 'barcode', return_value=png.getvalue()))
        cls.company = cls.env.company
        cls.Layout = cls.env['om.report.layout']
        cls.designed_view = cls.env.ref('om_report_layout.external_layout_designed')
        cls.standard_view = cls.env.ref('web.external_layout_standard')
        cls.company.external_report_layout_id = cls.standard_view
        view = cls.env['ir.ui.view'].create({
            'name': 'om_rl_test_partner_report', 'type': 'qweb',
            'key': 'om_report_layout.test_partner_report', 'arch': PARTNER_REPORT,
        })
        cls.report = cls.env['ir.actions.report'].create({
            'name': 'Partner sheet', 'model': 'res.partner', 'report_type': 'qweb-pdf',
            'report_name': view.key,
        })
        internal = cls.env['ir.ui.view'].create({
            'name': 'om_rl_test_partner_internal', 'type': 'qweb',
            'key': 'om_report_layout.test_partner_internal', 'arch': INTERNAL_REPORT,
        })
        cls.internal_report = cls.env['ir.actions.report'].create({
            'name': 'Partner internal', 'model': 'res.partner', 'report_type': 'qweb-pdf',
            'report_name': internal.key,
        })
        cls.long_partner = cls.env['res.partner'].create({'name': 'Long Partner', 'color': 3, 'ref': 'BIG'})
        cls.short_partner = cls.env['res.partner'].create({'name': 'Short Partner', 'color': 0})
        cls.layout = cls.Layout.create({
            'name': 'Test layout',
            'company_id': cls.company.id,
            'header_mode': 'designed',
            'header_html_left': '<p>HEADLEFT {{company.name}}</p>',
            'header_html_right': '<p>DOC {{object.name}}</p>',
            'footer_mode': 'designed',
            'footer_html_left': '<p>FOOTLEFT</p>',
            'page_number': True,
            'page_number_format': 'page_of',
        })

    # helpers

    def _use_layout(self, layout=None):
        layout = layout or self.layout
        layout.action_set_company_default()
        return layout

    def _html(self, records, report=None, report_type='pdf'):
        report = report or self.report
        html = self.env['ir.actions.report']._render_qweb_html(
            report.id, records.ids, data={'report_type': report_type})[0]
        return html.decode() if isinstance(html, bytes) else str(html)

    def _pdf_pages(self, records, report=None):
        Report = self.env['ir.actions.report']
        if Report.get_wkhtmltopdf_state() not in ('ok', 'upgrade'):
            self.skipTest('wkhtmltopdf is not available')
        pdf = Report.with_context(force_report_rendering=True, report_pdf_no_attachment=True)._render_qweb_pdf(
            (report or self.report).id, records.ids)[0]
        reader = PdfFileReader(io.BytesIO(pdf), strict=False)
        return [re.sub(r'\s+', ' ', _page_text(page)) for page in reader.pages]

    # nothing changes without the designed layout

    def test_unchanged_without_designed_layout(self):
        """A company on an Odoo layout prints exactly what it printed before the module."""
        partners = self.long_partner | self.short_partner
        with_module = self._html(partners)
        views = self.env.ref('om_report_layout.external_layout') | self.env.ref('om_report_layout.internal_layout')
        views.active = False
        without_module = self._html(partners)
        self.assertEqual(with_module, without_module)
        self.assertNotIn('om_rl_', with_module)
        self.assertEqual(self.report.get_paperformat(), self.company.paperformat_id)
        views.active = True
        self._condition(self.layout, "[('ref', '=', 'NOMATCH')]")
        self.assertEqual(self._html(partners), without_module, 'a condition that does not match changes nothing')

    def test_designed_layout_without_layout_record_falls_back(self):
        self.company.write({'external_report_layout_id': self.designed_view.id})
        self.assertTrue(self.company.om_report_layout_id, 'a default layout is created for the company')
        self.company.om_report_layout_id = False
        html = self._html(self.short_partner)
        self.assertNotIn('om_rl_header', html)
        self.assertIn('o_standard_footer', html, 'the standard Odoo layout prints')

    # header and footer modes

    def test_designed_mode_and_placeholders(self):
        self._use_layout()
        html = self._html(self.short_partner)
        self.assertIn('om_rl_header', html)
        self.assertIn(f'HEADLEFT {self.company.name}', html)
        self.assertIn('DOC Short Partner', html)
        self.assertIn('FOOTLEFT', html)
        self.assertIn('<span class="page">', html)
        self.assertIn('<span class="topage">', html)

    def test_image_mode(self):
        self.layout.write({'header_mode': 'image', 'header_image': _png(), 'footer_mode': 'image',
                           'footer_image': _png((10, 90, 40))})
        self._use_layout()
        html = self._html(self.short_partner)
        self.assertEqual(html.count('src="data:image/png;base64,'), 2)
        self.assertNotIn('HEADLEFT', html)

    def test_odoo_mode(self):
        self.layout.write({'header_mode': 'odoo', 'footer_mode': 'designed'})
        self._use_layout()
        html = self._html(self.short_partner)
        self.assertIn('om_rl_odoo_header', html, "Odoo's header is kept inside the band")
        self.assertNotIn('om_rl_odoo_footer', html)
        self.assertIn('FOOTLEFT', html)
        self.assertEqual(html.count('class="header '), 1, 'one header per document for the PDF engine')
        self.assertIn('Short Partner', html)

    def test_blank_mode(self):
        self.layout.write({'header_mode': 'blank', 'footer_mode': 'blank', 'page_number': False})
        self._use_layout()
        html = self._html(self.short_partner)
        self.assertIn('om_rl_header', html)
        self.assertNotIn('HEADLEFT', html)
        self.assertNotIn('FOOTLEFT', html)

    def test_page_number_formats(self):
        layout = self.layout
        expected = {'page_of': 'Page 1 of 1', 'slash': '1 / 1', 'page': 'Page 1', 'dash': '- 1 -'}
        for fmt, text in expected.items():
            layout.page_number_format = fmt
            self.assertEqual(re.sub(r'<[^>]+>', '', str(layout._om_page_number_markup('html'))), text)
        layout.write({'page_number_format': 'custom', 'page_number_text': '<b>{page}</b>/{total}'})
        self.assertEqual(str(layout._om_page_number_markup('html')),
                         '&lt;b&gt;<span data-om-rl-page="1">1</span>&lt;/b&gt;/<span data-om-rl-topage="1">1</span>')
        self.assertIn('<span class="topage">', layout._om_page_number_markup('pdf'))

    # margins

    def test_margins_follow_bands(self):
        self.layout.write({'header_height': 42.3, 'header_gap': 5, 'footer_height': 18, 'footer_gap': 3})
        paperformat = self.layout.paperformat_id
        self.assertEqual(paperformat.margin_top, 48)
        self.assertEqual(paperformat.header_spacing, 48, 'the header starts at the top of the sheet')
        self.assertEqual(paperformat.margin_bottom, 21)
        Report = self.env['ir.actions.report']
        self.assertEqual(self.report.get_paperformat(), self.company.paperformat_id)
        report = self.report.with_context(om_rl_layout_id=self.layout.id)
        self.assertEqual(report.get_paperformat(), paperformat)
        # a report with its own paper format keeps its size and orientation, with the layout margins
        own = self.env['report.paperformat'].create({'name': 'Own', 'format': 'A5', 'orientation': 'Landscape'})
        self.report.paperformat_id = own
        used = report.get_paperformat()
        self.assertEqual((used.format, used.orientation, used.margin_top), ('A5', 'Landscape', 48))
        # the PDF engine reads the layout from the printed HTML
        self._use_layout()
        html = self._html(self.short_partner)
        self.assertIn(f'data-om-rl-layout="{self.layout.id}"', html)
        self.assertEqual(Report.get_paperformat(), self.company.paperformat_id)

    # which layout prints

    def _condition(self, layout, domain=None, reports=None, sequence=10):
        return self.env['om.report.layout.rule'].create({
            'layout_id': layout.id, 'model_id': self.env['ir.model']._get('res.partner').id,
            'domain': domain or False, 'report_ids': [(6, 0, reports.ids)] if reports else [], 'sequence': sequence,
        })

    def test_layout_order(self):
        Layout = self.Layout
        self.assertFalse(Layout._om_layout_for(self.company, self.short_partner, self.report),
                         'no layout for a company on an Odoo layout')
        self._use_layout()
        by_condition = Layout.create({'name': 'Condition', 'company_id': self.company.id})
        on_report = Layout.create({'name': 'Report', 'company_id': self.company.id})
        self._condition(by_condition, "[('ref', '=', 'BIG')]")
        self.assertEqual(Layout._om_layout_for(self.company, self.long_partner, self.report), by_condition)
        self.assertEqual(Layout._om_layout_for(self.company, self.short_partner, self.report), self.layout,
                         'no matching condition: the company default')
        on_report.report_ids = self.report
        self.assertEqual(Layout._om_layout_for(self.company, self.long_partner, self.report), by_condition,
                         'a condition comes before the layout of the report')
        self.assertEqual(Layout._om_layout_for(self.company, self.short_partner, self.report), on_report,
                         'no matching condition: the layout of the report')
        self.assertEqual(Layout._om_layout_for(self.company, self.short_partner, self.internal_report), self.layout)

    def test_condition_sequence_and_reports(self):
        first = self.Layout.create({'name': 'First', 'company_id': self.company.id})
        second = self.Layout.create({'name': 'Second', 'company_id': self.company.id})
        self._condition(second, sequence=20)
        only_internal = self._condition(first, reports=self.internal_report, sequence=5)
        self.assertEqual(self.Layout._om_layout_for(self.company, self.short_partner, self.report), second,
                         'a condition restricted to other reports does not apply')
        self.assertEqual(self.Layout._om_layout_for(self.company, self.short_partner, self.internal_report), first)
        only_internal.active = False
        self.assertEqual(self.Layout._om_layout_for(self.company, self.short_partner, self.internal_report), second)

    def test_condition_needs_a_document_type(self):
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            self.env['om.report.layout.rule'].create({'layout_id': self.layout.id})
        with self.assertRaises(ValidationError):
            self._condition(self.layout, "[('nope', '=', 1)]")

    def test_condition_with_user_access(self):
        """The condition reads the document with the rights of the printing user."""
        self._condition(self.layout, "[('parent_id.name', '=', 'Hidden Parent')]")
        other = self.env['res.company'].create({'name': 'Other company'})
        parent = self.env['res.partner'].create({'name': 'Hidden Parent', 'company_id': other.id})
        child = self.env['res.partner'].create({'name': 'Child', 'parent_id': parent.id})
        self.assertEqual(self.Layout._om_layout_for(self.company, child, self.report), self.layout)
        internal = new_test_user(self.env, 'om_rl_cond', groups='base.group_user')
        self.assertFalse(
            self.Layout.with_user(internal)._om_layout_for(self.company, child.with_user(internal).sudo(), self.report),
            'a parent the user cannot read does not match, also for a document read with sudo')

    def test_report_layout_field(self):
        """A report with a layout prints with it, also when the company prints with an Odoo layout."""
        self.assertEqual(self.layout.report_count, 0)
        self.layout.report_ids = self.report
        self.assertEqual(self.report.with_company(self.company).om_report_layout_id, self.layout)
        self.layout.invalidate_recordset(['report_count', 'report_ids'])
        self.assertEqual(self.layout.report_count, 1)
        action = self.layout.action_view_reports()
        self.assertEqual(self.env['ir.actions.report'].search(action['domain']), self.report)
        html = self._html(self.short_partner)
        self.assertIn('HEADLEFT', html)
        other = self._html(self.short_partner, report=self.internal_report)
        self.assertNotIn('om_rl_', other, 'other reports keep the Odoo layout')
        other_company = self.env['res.company'].create({'name': 'Other company'})
        self.assertFalse(self.report.with_company(other_company).om_report_layout_id, 'each company chooses')
        self.layout.report_ids = False
        self.assertFalse(self.report.with_company(self.company).om_report_layout_id)

    def test_pdf_mixed_layouts(self):
        """Each document of a print gets its own layout and counts its own pages."""
        other = self.Layout.create({
            'name': 'Other', 'company_id': self.company.id, 'header_height': 80,
            'header_html_left': '<p>OTHERHEAD</p>', 'page_number_format': 'slash',
        })
        self._condition(other, "[('ref', '=', 'BIG')]")
        self.layout.report_ids = self.report
        pages = self._pdf_pages(self.short_partner | self.long_partner | self.short_partner.copy({'name': 'Third'}))
        self.assertIn('HEADLEFT', pages[0])
        self.assertIn('Page 1 of 1', pages[0])
        middle = pages[1:-1]
        self.assertTrue(middle and all('OTHERHEAD' in text for text in middle))
        self.assertIn(f'1 / {len(middle)}', middle[0])
        self.assertIn(f'{len(middle)} / {len(middle)}', middle[-1])
        self.assertIn('HEADLEFT', pages[-1])
        self.assertIn('Page 1 of 1', pages[-1])
        self.assertEqual(len(middle), len(self._pdf_pages(self.long_partner)), 'printed with the margins of its layout')

    # placeholders

    def test_placeholders_are_escaped_and_limited(self):
        partner = self.env['res.partner'].create({'name': '<script>alert(1)</script>'})
        self.layout.header_html_left = Markup(
            '<p>{{object.name}}|{{object.write}}|{{object.__class__}}|{{object.image_1920}}|{{env.cr}}|'
            '{{object.country_id.name}}</p>')
        out = str(self.layout._om_render_html('header_html_left', partner, self.company))
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', out)
        self.assertNotIn('<script>', out)
        self.assertEqual(out.count('|'), 5)
        self.assertNotIn('{{', out)
        self.assertNotIn('base64', out)

    def test_placeholders_follow_access_rights(self):
        """Fields and related records the printing user cannot read never print."""
        attachment = self.env['ir.attachment'].create({'name': 'doc.txt', 'raw': b'x'})
        token = attachment.sudo().generate_access_token()[0]
        self.layout.header_html_left = '<p>T={{object.access_token}}</p>'
        internal = new_test_user(self.env, 'om_rl_internal', groups='base.group_user')
        portal = new_test_user(self.env, 'om_rl_portal', groups='base.group_portal')
        as_internal = self.layout.with_user(internal)._om_render_html(
            'header_html_left', attachment.with_user(internal).sudo(), self.company)
        self.assertIn(f'T={token}', as_internal)
        as_portal = self.layout.with_user(portal)._om_render_html(
            'header_html_left', attachment.with_user(portal).sudo(), self.company)
        self.assertNotIn(token, as_portal, 'a field of a group the portal user is not in')
        # a related record of a company the user cannot access
        other = self.env['res.company'].create({'name': 'Other company'})
        parent = self.env['res.partner'].create({'name': 'Hidden Parent', 'company_id': other.id})
        child = self.env['res.partner'].create({'name': 'Child', 'parent_id': parent.id})
        self.layout.header_html_left = '<p>P={{object.parent_id.name}}</p>'
        as_internal = self.layout.with_user(internal)._om_render_html(
            'header_html_left', child.with_user(internal), self.company)
        self.assertNotIn('Hidden Parent', as_internal)
        as_admin = self.layout._om_render_html('header_html_left', child, self.company)
        self.assertIn('Hidden Parent', as_admin)

    # first page, last page, watermark, page numbers: real PDF

    def test_pdf_page_numbers_per_document(self):
        self._use_layout()
        pages = self._pdf_pages(self.long_partner | self.short_partner)
        self.assertGreater(len(pages), 2)
        total = len(pages) - 1
        for number, text in enumerate(pages[:-1], start=1):
            self.assertIn(f'Page {number} of {total}', text)
        self.assertIn('Page 1 of 1', pages[-1], 'each document counts its own pages')

    def test_pdf_first_and_last_page(self):
        self.layout.write({
            'first_page_header': 'html', 'first_header_html': '<p>FIRSTONLY {{object.name}}</p>',
            'last_page_html': '<p>LASTONLY {{object.name}}</p>',
        })
        self._use_layout()
        pages = self._pdf_pages(self.long_partner | self.short_partner)
        first_pages = [i for i, text in enumerate(pages) if 'FIRSTONLY' in text]
        last_pages = [i for i, text in enumerate(pages) if 'LASTONLY' in text]
        self.assertEqual(first_pages, [0, len(pages) - 1])
        self.assertEqual(last_pages, [len(pages) - 2, len(pages) - 1])
        self.assertIn('DOC Long Partner', pages[1], 'the other pages keep the normal header')
        self.assertNotIn('FIRSTONLY', pages[1])

    def test_pdf_watermark_condition(self):
        self.layout.watermark_ids = [(0, 0, {
            'text': 'COMPANYMARK', 'model_id': self.env['ir.model']._get('res.partner').id,
            'domain': "[('ref', '=', 'BIG')]",
        })]
        self._use_layout()
        pages = self._pdf_pages(self.long_partner | self.short_partner)
        self.assertTrue(all('COMPANYMARK' in text for text in pages[:-1]))
        self.assertNotIn('COMPANYMARK', pages[-1], 'the condition does not match the person')

    def test_stamp_background_and_watermark(self):
        """Background under and watermark over the pages, without the PDF engine."""
        stream = io.BytesIO()
        pdf = canvas.Canvas(stream)
        for text in ('PAGEONE', 'PAGETWO'):
            pdf.drawString(100, 700, text)
            pdf.showPage()
        pdf.save()
        background = io.BytesIO()
        pdf = canvas.Canvas(background)
        pdf.drawString(100, 100, 'LETTERPAPER')
        pdf.showPage()
        pdf.save()
        self.layout.write({
            'background_type': 'pdf', 'background_pdf': base64.b64encode(background.getvalue()).decode(),
            'background_pages': 'first',
            'watermark_ids': [(0, 0, {'text': 'DRAFTMARK'})],
        })
        result = self.layout._om_stamp_pdf(stream.getvalue(), self.short_partner)
        reader = PdfFileReader(io.BytesIO(result), strict=False)
        texts = [_page_text(page) for page in reader.pages]
        self.assertIn('LETTERPAPER', texts[0])
        self.assertNotIn('LETTERPAPER', texts[1], 'background on the first page only')
        self.assertTrue(all('DRAFTMARK' in t and n in t for t, n in zip(texts, ('PAGEONE', 'PAGETWO'), strict=True)))

    def test_bad_background_pdf(self):
        with self.assertRaises(ValidationError):
            self.layout.write({'background_type': 'pdf', 'background_pdf': base64.b64encode(b'nope').decode()})

    # internal reports

    def test_internal_layout_option(self):
        self._use_layout()
        html = self._html(self.short_partner, report=self.internal_report)
        self.assertNotIn('om_rl_header', html, 'off by default')
        self.layout.apply_internal = True
        html = self._html(self.short_partner, report=self.internal_report)
        self.assertIn('om_rl_header', html)
        self.assertIn('HEADLEFT', html)

    # designer, templates, import / export

    def test_preview(self):
        with Form(self.Layout) as form:
            form.name = 'Previewed'
            form.preview_report_id = self.report
        layout = form.save()
        self.assertTrue(layout.preview_html)

    def test_colours_and_accent_bar(self):
        self._use_layout()
        self.layout.write({'header_bg_color': '#123456', 'accent_bar': 'top', 'accent_color': '#abcdef',
                           'footer_text_color': 'red; background: url(x)', 'line_color': '#00ff00'})
        html = self._html(self.short_partner)
        self.assertIn('background-color: #123456', html)
        self.assertIn('om_rl_accent', html)
        self.assertIn('#abcdef', html)
        self.assertIn('solid #00ff00', html)
        self.assertNotIn('url(x)', html, 'only colours are written in the style')

    def test_body_font_and_colours(self):
        """The body look of a layout prints only on its documents; empty fields keep the company look."""
        self._use_layout()
        html = self._html(self.short_partner)
        self.assertNotIn('.om_rl_body_', html, 'no body style when the layout sets none')
        self.assertIn('o_report_layout_standard', html, 'the table design of the company')
        self.layout.write({'body_font': 'Tajawal', 'body_primary_color': '#AA0000', 'body_secondary_color': '#00a'})
        html = self._html(self.short_partner)
        scope = f'.om_rl_body_{self.layout.id}'
        self.assertIn(f'om_rl_body_{self.layout.id}"', html, 'the body has the class of the layout')
        self.assertIn(f'{scope} {{ font-family: Tajawal, sans-serif !important; }}', html)
        self.assertIn('color: #aa0000 !important', html)
        self.assertIn(f'{scope} #informations strong, {scope} table thead {{ color: #0000aa !important; }}', html)
        self.layout.write({'body_primary_color': 'red; } body { display: none', 'body_secondary_color': False})
        html = self._html(self.short_partner)
        self.assertNotIn('display: none', html, 'only colours are written in the style')
        self.layout.company_id.external_report_layout_id = self.standard_view
        self.assertNotIn('om_rl_body_', self._html(self.short_partner), 'other layouts are not touched')

    def test_logo_colours(self):
        self.company.logo = _png((200, 30, 30))
        self.layout.action_use_logo_colors()
        primary, secondary = self.env['base.document.layout'].extract_image_primary_secondary_colors(
            self.company.logo)
        self.assertEqual(self.layout.body_primary_color, primary)
        self.assertEqual(self.layout.accent_color, primary)
        self.assertEqual(self.layout.body_secondary_color, secondary)
        self.company.logo = False
        with self.assertRaises(UserError):
            self.layout.action_use_logo_colors()

    def test_company_text_placeholders(self):
        """Texts of Document Layout print as HTML, sanitized; empty details give the address."""
        self.company.write({'report_header': '<p>Tagline <b>bold</b></p>', 'report_footer': '<p>Bank FOOT1</p>',
                            'company_details': False})
        self.env.cr.execute(
            "UPDATE res_company SET report_footer = jsonb_build_object(%s, %s) WHERE id = %s",
            [self.env.lang or 'en_US', '<p>Bank FOOT1</p><script>alert(1)</script><img src=x onerror="alert(2)">',
             self.company.id])
        self.company.invalidate_recordset(['report_footer'])
        self.layout.header_html_left = '<p>{{company_tagline}}</p><div>{{company_details}}</div>'
        self.layout.footer_html_left = '<div>{{company_footer}}</div>'
        header = str(self.layout._om_render_html('header_html_left', self.short_partner, self.company))
        footer = str(self.layout._om_render_html('footer_html_left', self.short_partner, self.company))
        self.assertIn('Tagline <b>bold</b>', header)
        self.assertIn(str(escape(self.company.partner_id.contact_address.split('\n')[0])), header,
                      'empty company details: the address, as in Odoo')
        self.assertIn('Bank FOOT1', footer)
        self.assertNotIn('<script', footer)
        self.assertNotIn('onerror', footer)

    # gallery of designs

    def test_designs_load_without_problem(self):
        with self.assertNoLogs('odoo.addons.om_report_layout.models.designs', 'WARNING'):
            designs = designs_module._read_all(self.Layout._fields)
        self.assertGreaterEqual(len(designs), 16)
        keys = [d['key'] for d in designs]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn(designs_module.DEFAULT_DESIGN, keys)
        for design in designs:
            self.assertTrue(all(design[k] for k in ('name', 'description', 'tags', 'values')), design['key'])
        letterhead = next(d for d in designs if d['key'] == 'letterhead')
        self.assertTrue(base64.b64decode(letterhead['values']['header_image']).startswith(b'\x89PNG'))

    def test_design_file_checks(self):
        data = {'name': 'Bad', 'values': {
            'header_height': 20, 'bogus': 1, 'header_mode': 'nope', 'header_image': '../secret.png',
            'header_bg_color': 'red', 'margin_left': -3, 'name': 'Other', 'company_id': 1}}
        with self.assertLogs('odoo.addons.om_report_layout.models.designs', 'WARNING') as logs:
            design = designs_module._parse('bad', data, self.Layout._fields)
        self.assertEqual(design['values'], {'header_height': 20.0})
        self.assertEqual(len(logs.output), 7)
        with self.assertLogs('odoo.addons.om_report_layout.models.designs', 'WARNING'):
            self.assertIsNone(designs_module._parse('bad', {'values': {}}, self.Layout._fields))

    def test_gallery_previews_create_nothing(self):
        designs = self.Layout.om_gallery_designs()
        self.assertTrue(all(set(d) == {'key', 'name', 'description', 'tags'} for d in designs))
        count = self.Layout.search_count([])
        previews = self.Layout.om_gallery_previews([d['key'] for d in designs] + ['blank', 'missing'])
        self.assertEqual(self.Layout.search_count([]), count, 'previews are rendered in memory')
        self.assertFalse(previews['missing'])
        for design in designs:
            self.assertIn('om_rl_header', previews[design['key']] or '', design['key'])
        self.assertFalse(self.env['ir.model.data'].search_count([('model', '=', 'om.report.layout')]),
                         'designs are files, not records')

    def test_gallery_previews_cached(self):
        """A second opening of the gallery does not render the designs again."""
        layout_module._GALLERY_CACHE.clear()
        first = self.Layout.om_gallery_previews(['classic'])
        with patch.object(type(self.Layout), '_om_preview_html', side_effect=AssertionError('rendered again')):
            self.assertEqual(self.Layout.om_gallery_previews(['classic']), first)

    def test_qr_code_problem(self):
        """A server that cannot draw QR codes prints an empty box and says it once."""
        layout_module._QR_PROBLEM.clear()
        self.layout.header_html_left = '<p>{{qr_document}}</p>'
        Report = type(self.env['ir.actions.report'])
        with patch.object(Report, 'barcode', side_effect=RuntimeError('no PNG backend')), \
                self.assertLogs('odoo.addons.om_report_layout.models.om_report_layout', 'WARNING') as logs:
            html = self.layout._om_render_html('header_html_left', self.short_partner, self.company)
            self.layout._om_render_html('header_html_left', self.long_partner, self.company)
        self.assertIn('border: 1px dashed', html)
        self.assertEqual(len(logs.output), 1)

    def test_gallery_use(self):
        action = self.Layout.om_gallery_use('modern_band')
        layout = self.Layout.browse(action['res_id'])
        self.assertEqual(layout.name, 'Modern band')
        self.assertEqual(layout.header_bg_color, '#1f2d54')
        self.assertEqual(layout.accent_bar, 'bottom')
        self.assertEqual(layout.company_id, self.env.company)
        self.assertTrue(layout.paperformat_id)
        blank = self.Layout.browse(self.Layout.om_gallery_use('blank')['res_id'])
        self.assertEqual(blank.header_mode, 'designed')
        self.assertFalse(blank.header_bg_color)
        with self.assertRaises(UserError):
            self.Layout.om_gallery_use('missing')

    def test_every_design_prints(self):
        for design in self.Layout.om_gallery_designs():
            layout = self.Layout._om_create_from_design(design['key'])
            self._use_layout(layout)
            pages = self._pdf_pages(self.short_partner)
            self.assertTrue(pages and 'Short Partner' in pages[0], design['key'])

    def test_demo_layouts(self):
        company = self.env['res.company'].create({'name': 'Demo company'})
        before = company.external_report_layout_id
        created = self.Layout._om_create_demo_layouts(['minimal', 'clinic', 'missing'], company.id)
        self.assertEqual(sorted(created.mapped('name')), ['Clinic', 'Minimal'])
        self.assertEqual(created.company_id, company)
        self.assertFalse(self.Layout._om_create_demo_layouts(['minimal'], company.id), 'names already used')
        self.assertEqual(company.external_report_layout_id, before, 'the company keeps its layout')

    def test_export_import(self):
        self.layout.write({'header_image': _png(), 'watermark_ids': [(0, 0, {'text': 'COPY'})]})
        data = json.loads(json.dumps(self.layout._om_export_data()))
        other = self.env['res.company'].create({'name': 'Second company'})
        copy = self.Layout._om_import_data(data, company=other)
        self.assertEqual(copy.company_id, other)
        self.assertEqual(copy.header_html_left, self.layout.header_html_left)
        self.assertEqual(copy.header_image, self.layout.header_image)
        self.assertEqual(copy.watermark_ids.text, 'COPY')
        with self.assertRaises(UserError):
            self.Layout._om_import_data({'format': 'other'})

    # uninstall

    def test_uninstall_resets_companies(self):
        bold = self.env.ref('web.external_layout_bold')
        self.company.external_report_layout_id = bold
        self._use_layout()
        self.assertEqual(self.company.om_report_layout_previous_id, bold)
        paperformat = self.layout.paperformat_id
        uninstall_hook(self.env.cr, self.env.registry)
        self.assertEqual(self.company.external_report_layout_id, bold, 'the Odoo layout of before')
        self.assertFalse(paperformat.exists(), 'the own paper format is removed')

    def test_delete_default_layout_in_use(self):
        self._use_layout()
        with self.assertRaises(UserError):
            self.layout.unlink()
