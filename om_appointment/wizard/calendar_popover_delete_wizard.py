from odoo import models


class CalendarPopoverDeleteWizard(models.TransientModel):
    _inherit = 'calendar.popover.delete.wizard'

    def action_send_mail_and_delete(self):
        # the message of the wizard already tells the customer: no second email for the booking
        self = self.with_context(om_appointment_no_mail=True)
        return super().action_send_mail_and_delete()
