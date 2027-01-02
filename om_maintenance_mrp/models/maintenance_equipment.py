from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    workcenter_id = fields.Many2one(
        'mrp.workcenter', string="Work Center", check_company=True, index='btree_not_null', tracking=True,
        help="The planned maintenance of this equipment takes the time of this work center.")

    @api.constrains('workcenter_id', 'company_id')
    def _check_workcenter_company(self):
        for equipment in self:
            company = equipment.sudo().workcenter_id.company_id
            if company and equipment.company_id and company != equipment.company_id:
                raise ValidationError(self.env._(
                    "%(equipment)s and its work center belong to different companies.",
                    equipment=equipment.display_name))

    def write(self, vals):
        if 'workcenter_id' not in vals:
            return super().write(vals)
        moved = self.filtered(lambda equipment: equipment.sudo().workcenter_id.id != vals['workcenter_id'])
        # count what the old work center did before leaving it
        moved.counter_ids._refresh_feed()
        res = super().write(vals)
        moved.counter_ids._start_feed()
        requests = self.env['maintenance.request'].sudo().search([
            ('equipment_id', 'in', moved.ids), ('state', 'not in', ('done', 'cancelled'))])
        requests.write({'workcenter_id': vals['workcenter_id']})
        return res
