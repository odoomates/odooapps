from markupsafe import Markup

from odoo import _, api, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._om_ai_ensure_chat()
        return users

    def write(self, vals):
        res = super().write(vals)
        if 'groups_id' in vals or any(key.startswith(('in_group_', 'sel_groups_')) for key in vals):
            self._om_ai_ensure_chat()
        return res

    def _om_ai_ensure_chat(self):
        """Open a chat with the AI Assistant for internal users who may use AI."""
        partner = self.env.ref('om_ai.partner_ai_assistant', raise_if_not_found=False)
        if not partner:
            return
        Channel = self.env['mail.channel'].sudo()
        for user in self.filtered(lambda u: not u.share and u.active and u.has_group('om_ai.group_ai_user')):
            if Channel.search_count([
                ('channel_type', '=', 'chat'),
                ('channel_member_ids.partner_id', '=', partner.id),
                ('channel_member_ids.partner_id', '=', user.partner_id.id),
            ], limit=1):
                continue
            info = Channel.with_user(user).with_context(mail_create_nosubscribe=True).channel_get(
                [partner.id])
            channel = Channel.browse(info['id'])
            channel.message_post(
                author_id=partner.id,
                body=Markup('<p>%s</p><p>%s</p>') % (
                    _('Hello, I am your AI Assistant.'),
                    _('Ask me anything, for example: "How many customers do we have in Belgium?" '
                      'I only look at records you are allowed to see.'),
                ),
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )

    def _om_ai_open_assistant(self):
        """Open the user's chat with the AI Assistant in Discuss."""
        self.ensure_one()
        self._om_ai_ensure_chat()
        partner = self.env.ref('om_ai.partner_ai_assistant')
        channel = self.env['mail.channel'].with_user(self).channel_get([partner.id])
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'name': _('AI Assistant'),
            'params': {'default_active_id': 'mail.channel_%s' % channel['id'], 'om_ai_assistant': True},
        }
