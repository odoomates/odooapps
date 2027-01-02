from odoo import api, fields, models


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    counter_ids = fields.One2many('om.maintenance.counter', 'equipment_id', string="Counters")
    plan_line_ids = fields.One2many('om.maintenance.plan.line', 'equipment_id', string="Preventive Maintenance")
    plan_line_count = fields.Integer(compute='_compute_plan_line_count', string="Plans")

    def _compute_plan_line_count(self):
        counts = dict(self.env['om.maintenance.plan.line']._read_group(
            [('equipment_id', 'in', self.ids)], ['equipment_id'], ['__count']))
        for equipment in self:
            equipment.plan_line_count = counts.get(equipment, 0)

    @api.model_create_multi
    def create(self, vals_list):
        equipment = super().create(vals_list)
        equipment._sync_plan_lines()
        return equipment

    def write(self, vals):
        changed = {'category_id', 'company_id', 'active'} & set(vals)
        categories = self.category_id if changed else None
        res = super().write(vals)
        if changed:
            self._sync_plan_lines(categories)
        return res

    def _sync_plan_lines(self, categories=None):
        """ Update the plans of this equipment and of its categories, also of the ones it just left. """
        categories = self.category_id | (categories or self.env['maintenance.equipment.category'])
        self.env['om.maintenance.plan'].sudo().search([
            '|', ('equipment_id', 'in', self.ids), ('category_id', 'in', categories.ids)])._sync_lines()

    def action_view_plan_lines(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_maintenance_plan.om_maintenance_plan_line_action')
        action['domain'] = [('equipment_id', '=', self.id)]
        action['context'] = {}
        return action
