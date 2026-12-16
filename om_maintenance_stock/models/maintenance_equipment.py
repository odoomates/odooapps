from odoo import fields, models


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    parts_cost = fields.Monetary(compute='_compute_parts_cost', string="Cost of Parts", compute_sudo=True,
                                 groups="maintenance.group_equipment_manager",
                                 help="Parts used on all the maintenance requests of this equipment.")
    currency_id = fields.Many2one('res.currency', compute='_compute_parts_cost', compute_sudo=True)

    def _compute_parts_cost(self):
        moves = dict(self.env['stock.move']._read_group(
            [('maintenance_request_id.equipment_id', 'in', self.ids), ('state', '=', 'done')],
            ['maintenance_request_id'], ['id:recordset']))
        costs = {}
        for request, request_moves in moves.items():
            costs[request.equipment_id] = costs.get(request.equipment_id, 0.0) + request_moves._maintenance_cost()
        for equipment in self:
            equipment.currency_id = (equipment.company_id or self.env.company).currency_id
            equipment.parts_cost = costs.get(equipment, 0.0)

    def action_view_parts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Parts Used"),
            'res_model': 'stock.move',
            'view_mode': 'list,form',
            'views': [(self.env.ref('om_maintenance_stock.stock_move_view_list_maintenance').id, 'list'),
                      (False, 'form')],
            'domain': [('maintenance_request_id.equipment_id', '=', self.id), ('state', '=', 'done')],
            'context': {'create': False},
        }
