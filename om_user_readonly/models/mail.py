# The chatter: a read-only user posts nothing (messages, notes, reactions),
# plans and marks no activity, follows nothing and uploads no file. What Odoo
# itself posts with sudo for the user goes on; OdooBot's welcome, created as
# the user, waits (res_users.py).
from odoo import api, models

from .readonly import is_readonly, refused


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    @api.model
    def _get_mail_message_access(self, res_ids, operation, model_name=None):
        # posting (and uploading a file to post) is allowed on no record: the
        # operation asked of the document is one a read-only user never has
        if operation != 'read' and is_readonly(self.env):
            return 'unlink'
        return super()._get_mail_message_access(res_ids, operation, model_name=model_name)

    def message_post(self, **kwargs):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().message_post(**kwargs)

    def message_subscribe(self, partner_ids=None, subtype_ids=None):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().message_subscribe(partner_ids=partner_ids, subtype_ids=subtype_ids)

    def message_unsubscribe(self, partner_ids=None):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().message_unsubscribe(partner_ids=partner_ids)


class MailMessage(models.Model):
    _inherit = 'mail.message'

    def _update_content(self, body, attachment_ids):
        # Odoo 15 edits a message of the user's own with sudo: the user of the
        # request is still the one who asks
        if is_readonly(self.env):
            raise refused(self.env)
        return super()._update_content(body, attachment_ids)

    def _message_add_reaction(self, content):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super()._message_add_reaction(content)

    def _message_remove_reaction(self, content):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super()._message_remove_reaction(content)


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().write(vals)

    def unlink(self):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().unlink()

    def _action_done(self, feedback=False, attachment_ids=None):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super()._action_done(feedback=feedback, attachment_ids=attachment_ids)
