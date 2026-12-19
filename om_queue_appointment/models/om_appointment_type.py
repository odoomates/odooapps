from odoo import fields, models


class OmAppointmentType(models.Model):
    _inherit = 'om.appointment.type'

    queue_service_id = fields.Many2one(
        'om.queue.service', ondelete='set null',
        domain="[('company_id', 'in', (company_id, False))]",
        help="Checking in a booking of this type issues a token of this service. Empty: no check-in.")
