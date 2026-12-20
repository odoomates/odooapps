import io
import re
from collections import OrderedDict

from odoo import api, fields, models

MARKER_RE = re.compile(rb'data-om-rl-layout="(\d+)"')


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    om_report_layout_id = fields.Many2one(
        'om.report.layout', 'Report layout', company_dependent=True,
        domain="[('company_id', '=', current_company_id)]",
        help='Documents printed with this report use this layout (each company chooses its own), unless a '
             'condition of a layout matches the document. Empty: the default layout of the company.')

    def _get_rendering_context(self, report, docids, data):
        data = super()._get_rendering_context(report, docids, data)
        data.setdefault('om_rl_report', report)
        return data

    def get_paperformat(self):
        layout = self._om_rl_context_layout()
        if layout:
            return layout._om_paperformat_for(self[:1])
        return super().get_paperformat()

    def get_paperformat_by_xmlid(self, xml_id):
        layout = self._om_rl_context_layout()
        if layout:
            report = self.env.ref(xml_id, raise_if_not_found=False) if xml_id else None
            return layout._om_paperformat_for(report if report and report._name == self._name else None)
        return super().get_paperformat_by_xmlid(xml_id)

    def _om_rl_context_layout(self):
        layout_id = self.env.context.get('om_rl_layout_id')
        if not layout_id:
            return None
        return self.env['om.report.layout'].sudo().browse(layout_id).exists() or None

    @api.model
    def _run_wkhtmltopdf(self, bodies, report_ref=False, header=None, footer=None, landscape=False,
                         specific_paperformat_args=None, set_viewport_size=False):
        # the margins follow the bands of the layout the HTML was printed with
        if not self.env.context.get('om_rl_layout_id'):
            for body in bodies or []:
                content = body if isinstance(body, bytes) else str(body).encode()
                match = MARKER_RE.search(content)
                if match:
                    self = self.with_context(om_rl_layout_id=int(match.group(1)))
                    break
        return super()._run_wkhtmltopdf(
            bodies, report_ref=report_ref, header=header, footer=footer, landscape=landscape,
            specific_paperformat_args=specific_paperformat_args, set_viewport_size=set_viewport_size)

    def _om_rl_layouts(self, report, res_ids):
        """{res_id: layout} of the records printed with the designed layout."""
        Layout = self.env['om.report.layout']
        result = {}
        if not report.model or report.model not in self.env:
            return result
        for record in self.env[report.model].browse(res_ids).exists():
            company = record.company_id.sudo() if 'company_id' in record and record.company_id else self.env.company
            layout = Layout._om_layout_for(company, record, report)
            if layout:
                result[record.id] = layout
        return result

    def _render_qweb_pdf_prepare_streams(self, report_ref, data, res_ids=None):
        if self.env.context.get('om_rl_test') or not res_ids or len(res_ids) != len(set(res_ids)):
            return super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)
        report = self._get_report(report_ref)
        layouts = self._om_rl_layouts(report, res_ids)
        if not layouts:
            return super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)
        records = self.env[report.model].browse(res_ids)
        margins = {repr(layout._om_margins()) for layout in layouts.values()}
        stamped = any(layout._om_needs_stamp(rec) for rec in records if (layout := layouts.get(rec.id)))
        single = self.env.context.get('om_rl_single')
        if not single and len(res_ids) > 1 and (len(margins) > 1 or len(layouts) != len(res_ids) or stamped):
            # one PDF engine run per document: margins differ, or pages get a background/watermark
            streams = OrderedDict()
            for res_id in res_ids:
                streams.update(self.with_context(om_rl_single=True)._render_qweb_pdf_prepare_streams(
                    report_ref, data, res_ids=[res_id]))
            return streams
        streams = super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)
        if stamped:
            for res_id, stream_data in streams.items():
                layout = layouts.get(res_id)
                if layout and stream_data.get('stream') and not stream_data.get('attachment'):
                    content = layout._om_stamp_pdf(stream_data['stream'].getvalue(), records.browse(res_id))
                    stream_data['stream'] = io.BytesIO(content)
        return streams
