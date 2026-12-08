# The chatter: a read-only user posts nothing (messages, notes, reactions),
# plans and marks no activity, follows nothing and uploads no file. What Odoo
# itself posts with sudo for the user (OdooBot's welcome) goes on.
from odoo import api, models
from odoo.fields import Domain

from .readonly import is_readonly, refused


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _mail_get_operation_for_mail_message_operation(self, message_operation):
        # posting (and uploading a file to post) matches no record
        if message_operation != 'read' and is_readonly(self.env):
            return ((Domain.FALSE, 'read'),)
        return super()._mail_get_operation_for_mail_message_operation(message_operation)


class MailThread(models.AbstractModel):
    _inherit = 'mail.thread'

    def message_post(self, **kwargs):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super().message_post(**kwargs)

    def _message_update_content(self, message, /, **kwargs):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super()._message_update_content(message, **kwargs)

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

    def _message_reaction(self, content, action, partner, guest, store=None):
        if not self.env.su and is_readonly(self.env):
            raise refused(self.env)
        return super()._message_reaction(content, action, partner, guest, store=store)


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
