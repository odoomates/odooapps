import json

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request
from odoo.http import content_disposition


class OmReportLayoutController(http.Controller):

    @http.route('/om_report_layout/export/<int:layout_id>', type='http', auth='user')
    def export_layout(self, layout_id):
        layout = request.env['om.report.layout'].browse(layout_id).exists()
        if not layout:
            raise NotFound()
        layout.check_access_rights('write')
        layout.check_access_rule('write')
        content = json.dumps(layout._om_export_data(), indent=1, ensure_ascii=False)
        name = f'{layout.name or "layout"}.json'
        return request.make_response(content, headers=[
            ('Content-Type', 'application/json'),
            ('Content-Disposition', content_disposition(name)),
        ])

    @http.route('/om_report_layout/test_pdf/<int:layout_id>', type='http', auth='user')
    def test_pdf(self, layout_id, report_id=None, res_id=None):
        layout = request.env['om.report.layout'].browse(layout_id).exists()
        if not layout or not report_id or not res_id:
            raise NotFound()
        layout.check_access_rights('write')
        layout.check_access_rule('write')
        Report = request.env['ir.actions.report']
        report = Report.browse(int(report_id)).exists()
        if not report:
            raise NotFound()
        record = request.env[report.model].browse(int(res_id)).exists()
        if not record:
            raise NotFound()
        record.check_access_rights('read')
        record.check_access_rule('read')
        pdf = Report.with_company(layout.company_id).with_context(
            om_rl_layout_id=layout.id, om_rl_test=True, report_pdf_no_attachment=True,
        )._render_qweb_pdf(report.id, record.ids, data={'om_rl_force_layout': layout})[0]
        pdf = layout._om_stamp_pdf(pdf, record)
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition', content_disposition('test.pdf', disposition_type='inline')),
        ])
