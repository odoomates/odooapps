from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools import check_links, get_links


class OmAppointmentResource(models.Model):
    _name = 'om.appointment.resource'
    _description = "Appointment Resource"
    _inherit = ['resource.mixin', 'image.mixin']
    _order = 'sequence, name, id'

    name = fields.Char(related='resource_id.name', store=True, readonly=False, required=True)
    active = fields.Boolean(related='resource_id.active', store=True, readonly=False, default=True)
    sequence = fields.Integer(default=10)
    capacity = fields.Integer(
        default=1, required=True, help="How many people fit in: the seats of a room, of a table or of a class."
    )
    description = fields.Text(translate=True, help="Shown to the customer who chooses.")
    type_ids = fields.Many2many('om.appointment.type', string="Appointment Types")
    booking_count = fields.Integer(compute='_compute_booking_count')

    _capacity_positive = models.Constraint('CHECK (capacity > 0)', "The capacity must be at least one.")

    def _compute_booking_count(self):
        counts = dict(
            self.env['om.appointment.booking']._read_group(
                [('resource_id', 'in', self.ids), ('state', '!=', 'cancelled')], ['resource_id'], ['__count']
            )
        )
        for resource in self:
            resource.booking_count = counts.get(resource, 0)

    def _prepare_resource_values(self, vals, tz):
        return {**super()._prepare_resource_values(vals, tz), 'resource_type': 'material'}

    @api.model_create_multi
    def create(self, vals_list):
        resources = super().create(vals_list)
        check_links(resources, {'type_ids', 'resource_id'})
        return resources

    def write(self, vals):
        links = vals.keys() & {'type_ids', 'resource_id'}
        old_links = get_links(self, links)
        res = super().write(vals)
        check_links(self, links, old_links)
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_keep_history(self):
        if self.env['om.appointment.booking'].sudo().search_count([('resource_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._("This resource has bookings. Archive it instead."))

    def action_view_bookings(self):
        action = self.env['ir.actions.actions']._for_xml_id('om_appointment.action_om_appointment_booking')
        return {**action, 'domain': [('resource_id', '=', self.id)], 'context': {'default_resource_id': self.id}}

    def action_view_leaves(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Days Off"),
            'res_model': 'resource.calendar.leaves',
            'view_mode': 'list,form',
            'domain': [('resource_id', '=', self.resource_id.id)],
            'context': {
                'default_resource_id': self.resource_id.id,
                'default_calendar_id': self.resource_calendar_id.id,
                'default_company_id': self.company_id.id,
            },
        }
