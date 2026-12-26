from odoo import models

KINDS = {'phonecall': 'call', 'meeting': 'meeting'}


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    def _action_done(self, feedback=False, attachment_ids=None):
        """ A call or a meeting done is an answer to the customer. """
        done = {}
        for activity in self:
            kind = KINDS.get(activity.activity_type_id.category)
            if kind and activity.res_model == 'crm.lead' and activity.res_id and not activity.date_done:
                done.setdefault(kind, set()).add(activity.res_id)
        result = super()._action_done(feedback=feedback, attachment_ids=attachment_ids)
        if not self.env.user.share:
            for kind, lead_ids in done.items():
                self.env['crm.lead'].browse(lead_ids)._om_response_later('_om_response_answered', kind, self.env.user)
        return result
