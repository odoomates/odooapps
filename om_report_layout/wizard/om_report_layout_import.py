import base64

from odoo import fields, models


class OmReportLayoutImport(models.TransientModel):
    _name = 'om.report.layout.import'
    _description = 'Import a Report Layout'

    file = fields.Binary(required=True)
    file_name = fields.Char()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def action_import(self):
        self.ensure_one()
        Layout = self.env['om.report.layout']
        data = Layout._om_parse_import_file(base64.b64decode(self.with_context(bin_size=False).file))
        layout = Layout._om_import_data(data, company=self.company_id)
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'om.report.layout',
            'res_id': layout.id,
            'view_mode': 'form',
            'target': 'current',
        }
