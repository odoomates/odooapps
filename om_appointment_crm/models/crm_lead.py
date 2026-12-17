from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    om_appointment_booking_ids = fields.One2many(
        'om.appointment.booking', 'lead_id', string="Appointments", groups='om_appointment.group_appointment_user'
    )
    om_appointment_booking_count = fields.Integer(
        compute='_compute_om_appointment_booking_count', groups='om_appointment.group_appointment_user'
    )

    @api.depends('om_appointment_booking_ids')
    def _compute_om_appointment_booking_count(self):
        counts = dict(
            self.env['om.appointment.booking']._read_group([('lead_id', 'in', self.ids)], ['lead_id'], ['__count'])
        )
        for lead in self:
            lead.om_appointment_booking_count = counts.get(lead, 0)

    def log_meeting(self, meeting):
        # a person booked can change their meeting, with or without rights on the opportunity
        if self.sudo().om_appointment_booking_ids:
            self = self.sudo()
        return super().log_meeting(meeting)

    def action_view_om_appointment_bookings(self):
        self.ensure_one()
        return {
            **self.env['ir.actions.act_window']._for_xml_id('om_appointment.action_om_appointment_booking'),
            'domain': [('lead_id', '=', self.id)],
            'context': {},
        }
