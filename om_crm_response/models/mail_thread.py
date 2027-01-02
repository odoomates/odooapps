from odoo import api, models


def is_automatic(message):
    """ Whether an email was written by a machine: an absence message, a
    receipt. RFC 3834, and what the programs before it send. """
    automatic = (message.get('Auto-Submitted') or 'no').split(';')[0].strip().lower()
    return automatic != 'no' or (message.get('Precedence') or '').strip().lower() == 'auto_reply' \
        or bool(message.get('X-Autoreply') or message.get('X-Autorespond'))


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    @api.model
    def _message_route_process(self, message, message_dict, routes):
        """ Nobody has to answer an absence message. """
        if is_automatic(message):
            self = self.with_context(om_response_automatic=True)
        return super()._message_route_process(message, message_dict, routes)
