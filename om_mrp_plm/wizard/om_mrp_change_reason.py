from odoo import fields, models


class OmMrpChangeReason(models.TransientModel):
    _name = 'om.mrp.change.reason'
    _description = "Reason on an Engineering Change"

    change_id = fields.Many2one('om.mrp.change', required=True, ondelete='cascade')
    mode = fields.Selection([('refuse', "Refuse"), ('keep', "Keep the Proposal")], required=True)
    conflict = fields.Html(related='change_id.conflict')
    reason = fields.Text(required=True)

    def action_confirm(self):
        self.ensure_one()
        if self.mode == 'refuse':
            self.change_id._refuse(self.reason)
        else:
            self.change_id._keep_proposal(self.reason)
        return {'type': 'ir.actions.act_window_close'}
