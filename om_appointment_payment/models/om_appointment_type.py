from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmAppointmentType(models.Model):
    _inherit = 'om.appointment.type'

    currency_id = fields.Many2one(related='company_id.currency_id')
    price = fields.Monetary(help="Paid online when the customer books. 0: the appointment is free.")
    price_per_person = fields.Boolean(string="Per Person", help="The price is multiplied by the number of people.")
    payment_minutes = fields.Integer(
        string="Time to Pay",
        default=20,
        help="Minutes during which the time is held for a customer who has not paid yet.",
    )
    has_payment_provider = fields.Boolean(compute='_compute_has_payment_provider')

    @api.constrains('price', 'payment_minutes')
    def _check_payment(self):
        for appointment_type in self:
            if appointment_type.price < 0:
                raise ValidationError(self.env._("The price cannot be negative."))
            if appointment_type.price and not 5 <= appointment_type.payment_minutes <= 1440:
                raise ValidationError(self.env._("The time to pay is between 5 minutes and one day."))

    @api.depends('company_id')
    def _compute_has_payment_provider(self):
        for appointment_type in self:
            appointment_type.has_payment_provider = bool(
                self.env['payment.provider']
                .sudo()
                .search_count(
                    [
                        *self.env['payment.provider']._check_company_domain(appointment_type.company_id),
                        ('code', '!=', 'none'),
                        ('state', '!=', 'disabled'),
                        ('is_published', '=', True),
                    ],
                    limit=1,
                )
            )

    def _get_price(self, seats=1):
        self.ensure_one()
        return self.currency_id.round(self.price * (seats if self.price_per_person else 1))
