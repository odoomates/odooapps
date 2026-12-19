from odoo import api, fields, models
from odoo.fields import Domain

OPEN_EXCLUDED_STATES = ('done', 'cancelled')


class MaintenanceEquipment(models.Model):
    _name = 'maintenance.equipment'
    _inherit = ['maintenance.equipment', 'om.web.plan.mixin']

    om_plan_status = fields.Selection(
        [('ok', "No Open Request"), ('open', "In Maintenance"), ('blocked', "Blocked")],
        string="Maintenance Status", compute='_compute_om_plan_maintenance',
        help="In Maintenance: a maintenance request is open. Blocked: an open request waits for changes.")
    om_plan_last_maintenance = fields.Date(
        string="Last Maintenance", compute='_compute_om_plan_maintenance',
        help="Close date of the last maintenance request done.")
    om_plan_next_maintenance = fields.Datetime(
        string="Next Maintenance", compute='_compute_om_plan_maintenance',
        help="Earliest scheduled date of the open maintenance requests.")

    @api.depends('maintenance_ids.state', 'maintenance_ids.close_date', 'maintenance_ids.schedule_date')
    def _compute_om_plan_maintenance(self):
        # status of the equipment the user can see, whoever the requests are assigned to
        groups = self.env['maintenance.request'].sudo()._read_group(
            Domain('equipment_id', 'in', self.filtered('id').ids),
            ['equipment_id', 'state'], ['close_date:max', 'schedule_date:min'])
        stats = {}
        for equipment, state, close_date, schedule_date in groups:
            stat = stats.setdefault(equipment.id, {'open': False, 'blocked': False, 'last': False, 'next': False})
            if state == 'done':
                stat['last'] = max(filter(None, (stat['last'], close_date)), default=False)
            elif state not in OPEN_EXCLUDED_STATES:
                stat['open'] = True
                stat['blocked'] = stat['blocked'] or state == 'changes_requested'
                stat['next'] = min(filter(None, (stat['next'], schedule_date)), default=False)
        for equipment in self:
            stat = stats.get(equipment.id, {})
            if stat.get('blocked'):
                equipment.om_plan_status = 'blocked'
            elif stat.get('open'):
                equipment.om_plan_status = 'open'
            else:
                equipment.om_plan_status = 'ok'
            equipment.om_plan_last_maintenance = stat.get('last', False)
            equipment.om_plan_next_maintenance = stat.get('next', False)
