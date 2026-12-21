from odoo import models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    def action_om_report_layout_designer(self):
        return self.env['ir.actions.act_window']._for_xml_id('om_report_layout.action_om_report_layout')
