import io
import re

from odoo import api, fields, models
from odoo.tools import config

MARKER_RE = re.compile(rb'data-om-rl-layout="(\d+)"')


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    om_report_layout_id = fields.Many2one(
        'om.report.layout', 'Report layout', company_dependent=True,
        domain="[('company_id', '=', current_company_id)]",
        help='Documents printed with this report use this layout (each company chooses its own), unless a '
             'condition of a layout matches the document. Empty: the default layout of the company.')

    def _get_rendering_context(self, docids, data):
        data = super()._get_rendering_context(docids, data)
        data.setdefault('om_rl_report', self[:1])
        return data

    def get_paperformat(self):
        layout = self._om_rl_context_layout()
        if layout:
            return layout._om_paperformat_for(self[:1])
        return super().get_paperformat()

    def _om_rl_context_layout(self):
        layout_id = self.env.context.get('om_rl_layout_id')
        if not layout_id:
            return None
        return self.env['om.report.layout'].sudo().browse(layout_id).exists() or None

    @api.model
    def _run_wkhtmltopdf(self, bodies, header=None, footer=None, landscape=False, specific_paperformat_args=None,
                         set_viewport_size=False):
        # the margins follow the bands of the layout the HTML was printed with
        if not self.env.context.get('om_rl_layout_id'):
            for body in bodies or []:
                content = body if isinstance(body, bytes) else str(body).encode()
                match = MARKER_RE.search(content)
                if match:
                    self = self.with_context(om_rl_layout_id=int(match.group(1)))
                    break
        return super()._run_wkhtmltopdf(
            bodies, header=header, footer=footer, landscape=landscape,
            specific_paperformat_args=specific_paperformat_args, set_viewport_size=set_viewport_size)

    def _om_rl_no_attachment(self):
        """The test print of the designer neither reads nor saves the attachment of the document."""
        return self.env.context.get('om_rl_test') or self.env.context.get('report_pdf_no_attachment')

    def retrieve_attachment(self, record):
        if self._om_rl_no_attachment():
            return None
        return super().retrieve_attachment(record)

    def _postprocess_pdf_report(self, record, buffer):
        if self._om_rl_no_attachment():
            return None
        return super()._postprocess_pdf_report(record, buffer)

    def _om_rl_layouts(self, res_ids):
        """{res_id: layout} of the records printed with the designed layout."""
        Layout = self.env['om.report.layout']
        result = {}
        report = self[:1]
        if not report.model or report.model not in self.env:
            return result
        for record in self.env[report.model].browse(res_ids).exists():
            company = record.company_id.sudo() if 'company_id' in record and record.company_id else self.env.company
            layout = Layout._om_layout_for(company, record, report)
            if layout:
                result[record.id] = layout
        return result

    def _render_qweb_pdf(self, res_ids=None, data=None):
        context = self.env.context
        testing = (config['test_enable'] or config['test_file']) and not context.get('force_report_rendering')
        if (testing or len(self) != 1 or context.get('om_rl_test') or context.get('om_rl_single')
                or not res_ids or len(res_ids) < 2 or len(res_ids) != len(set(res_ids))):
            return super()._render_qweb_pdf(res_ids=res_ids, data=data)
        layouts = self._om_rl_layouts(res_ids)
        if not layouts:
            return super()._render_qweb_pdf(res_ids=res_ids, data=data)
        records = self.env[self.sudo().model].browse(res_ids)
        margins = {repr(layout._om_margins()) for layout in layouts.values()}
        stamped = any(layout._om_needs_stamp(rec) for rec in records if (layout := layouts.get(rec.id)))
        if len(margins) == 1 and len(layouts) == len(res_ids) and not stamped:
            return super()._render_qweb_pdf(res_ids=res_ids, data=data)
        # one PDF engine run per document: margins differ, or pages get a background/watermark
        streams = [
            io.BytesIO(self.with_context(om_rl_single=True)._render_qweb_pdf(
                res_ids=[res_id], data=dict(data or {}))[0])
            for res_id in res_ids
        ]
        try:
            return self._merge_pdfs(streams), 'pdf'
        finally:
            for stream in streams:
                stream.close()

    def _post_pdf(self, save_in_attachment, pdf_content=None, res_ids=None):
        # one printed document: its background and watermarks, before it is saved as attachment
        if pdf_content and res_ids and len(res_ids) == 1 and res_ids[0] and len(self) == 1 \
                and not self.env.context.get('om_rl_test'):
            layout = self._om_rl_layouts(res_ids).get(res_ids[0])
            record = self.env[self.model].browse(res_ids[0])
            if layout and layout._om_needs_stamp(record):
                pdf_content = layout._om_stamp_pdf(pdf_content, record)
        return super()._post_pdf(save_in_attachment, pdf_content=pdf_content, res_ids=res_ids)
