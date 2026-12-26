from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    equipment_ids = fields.One2many('maintenance.equipment', 'workcenter_id')
    maintenance_open_count = fields.Integer(compute='_compute_maintenance_open_count', string="Open Maintenance")

    def _compute_maintenance_open_count(self):
        counts = dict(self.env['maintenance.request']._read_group(
            [('workcenter_id', 'in', self.ids), ('state', 'not in', ('done', 'cancelled'))],
            ['workcenter_id'], ['__count']))
        for workcenter in self:
            workcenter.maintenance_open_count = counts.get(workcenter, 0)

    def action_view_maintenance(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('maintenance.hr_equipment_request_action')
        action['domain'] = [('workcenter_id', '=', self.id)]
        action['context'] = {'search_default_todo': True, **self._maintenance_request_defaults()}
        return action

    def action_request_maintenance(self):
        """ New request for this work center, with the reason it is blocked for. """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Request Maintenance"),
            'res_model': 'maintenance.request',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'context': self._maintenance_request_defaults(),
        }

    def _maintenance_request_defaults(self):
        self.ensure_one()
        name = self.env._("Maintenance of %s", self.name)
        description = False
        if self.working_state == 'blocked':
            log = self.env['mrp.workcenter.productivity'].search(
                [('workcenter_id', '=', self.id), ('date_end', '=', False)], limit=1)
            name = f'{self.name}: {log.loss_id.name}'
            description = log.description
        defaults = {
            'default_name': name,
            'default_description': description,
            'default_workcenter_id': self.id,
            'default_maintenance_type': 'corrective',
        }
        if self.company_id:
            defaults['default_company_id'] = self.company_id.id
        if len(self.equipment_ids) == 1:
            defaults['default_equipment_id'] = self.equipment_ids.id
        return defaults


class MrpWorkcenterProductivity(models.Model):
    _inherit = 'mrp.workcenter.productivity'

    def button_block_and_request(self):
        self.button_block()
        return self.workcenter_id.action_request_maintenance()
