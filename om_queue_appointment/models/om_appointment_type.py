from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmAppointmentType(models.Model):
    _inherit = 'om.appointment.type'

    queue_service_id = fields.Many2one(
        'om.queue.service', ondelete='set null',
        domain="[('company_id', 'in', (company_id, False))]",
        help="Checking in a booking of this type issues a token of this service. Empty: no check-in.")

    @api.constrains('queue_service_id')
    def _check_queue_service_company(self):
        for appointment_type in self:
            company = appointment_type.queue_service_id.company_id
            if company and company != appointment_type.company_id:
                raise ValidationError(self.env._("Choose a queue service of the company of the appointment type."))
