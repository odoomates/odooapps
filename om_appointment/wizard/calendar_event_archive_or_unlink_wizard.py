from odoo import models


class CalendarEventArchiveOrUnlinkWizard(models.TransientModel):
    _inherit = 'calendar.event.archive.or.unlink.wizard'

    # the message of the wizard already tells the customer: no second email for the booking

    def action_send_mail_and_archive(self):
        self = self.with_context(om_appointment_no_mail=True)
        return super().action_send_mail_and_archive()

    def action_send_mail_and_unlink(self):
        self = self.with_context(om_appointment_no_mail=True)
        return super().action_send_mail_and_unlink()


class CalendarEventMultiArchiveOrUnlinkWizard(models.TransientModel):
    _inherit = 'calendar.event.multi.archive.or.unlink.wizard'

    def action_send_mails_and_archive(self):
        self = self.with_context(om_appointment_no_mail=True)
        return super().action_send_mails_and_archive()

    def action_send_mails_and_unlink(self):
        self = self.with_context(om_appointment_no_mail=True)
        return super().action_send_mails_and_unlink()
