from odoo import fields, models


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    om_appointment_booking_id = fields.Many2one(
        'om.appointment.booking', string="Appointment", index='btree_not_null', ondelete='set null', readonly=True
    )

    def _post_process(self):
        res = super()._post_process()
        for tx in self:
            if tx.om_appointment_booking_id and tx.operation != 'refund':
                tx.om_appointment_booking_id.sudo()._follow_payment(tx)
        return res
