from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_om_receipt_layout_id = fields.Many2one(
        related='pos_config_id.om_receipt_layout_id', readonly=False, string='Receipt Layout')
    pos_om_gift_receipt_layout_id = fields.Many2one(
        related='pos_config_id.om_gift_receipt_layout_id', readonly=False, string='Gift Receipt Layout')

    def action_om_design_receipt(self):
        self.ensure_one()
        config = self.pos_config_id
        layout = config.om_receipt_layout_id
        if not layout:
            layout = self.env['om.pos.receipt.layout'].create({
                'name': self.env._("%(pos)s receipt", pos=config.name),
                'company_id': config.company_id.id,
            })
            config.om_receipt_layout_id = layout
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Receipt Designer"),
            'res_model': 'om.pos.receipt.layout',
            'res_id': layout.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_om_choose_design(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'om_receipt_gallery',
            'name': self.env._("Choose a receipt design"),
            'target': 'new',
            'params': {'config_id': self.pos_config_id.id},
            'context': {'dialog_size': 'extra-large'},
        }
