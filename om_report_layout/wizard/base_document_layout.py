from odoo import api, fields, models

from ..models.res_company import DESIGNED_VIEW


class BaseDocumentLayout(models.TransientModel):
    _inherit = 'base.document.layout'

    om_is_designed_layout = fields.Boolean(compute='_compute_om_is_designed_layout')

    @api.depends('report_layout_id')
    def _compute_om_is_designed_layout(self):
        for wizard in self:
            wizard.om_is_designed_layout = wizard.report_layout_id.view_id.key == DESIGNED_VIEW

    def action_om_open_designer(self):
        """Keep the choices of the wizard (the company gets its designed layout) and open the layout."""
        self.ensure_one()
        self.company_id._om_ensure_default_layout()
        layout = self.company_id.om_report_layout_id
        action = self.env['ir.actions.act_window']._for_xml_id('om_report_layout.action_om_report_layout')
        if layout:
            action.update({'res_id': layout.id, 'view_mode': 'form', 'views': [(False, 'form')]})
        return action
