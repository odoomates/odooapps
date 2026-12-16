from odoo import fields, models


class OmMrpChangeOrders(models.TransientModel):
    _name = 'om.mrp.change.orders'
    _description = "Draft Orders of an Earlier Revision"

    change_id = fields.Many2one('om.mrp.change', required=True, readonly=True, ondelete='cascade')
    production_ids = fields.Many2many(
        'mrp.production', string="Draft Orders", domain="[('id', 'in', possible_production_ids)]")
    possible_production_ids = fields.Many2many('mrp.production', compute='_compute_possible_production_ids')

    def _compute_possible_production_ids(self):
        for wizard in self:
            wizard.possible_production_ids = self.env['mrp.production'].search(wizard.change_id._draft_order_domain())

    def action_confirm(self):
        self.ensure_one()
        (self.production_ids & self.possible_production_ids).action_om_use_current_revision()
        return {'type': 'ir.actions.act_window_close'}
