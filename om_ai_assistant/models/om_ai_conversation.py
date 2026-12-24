from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

MAX_QUESTION = 20000
RECENT = 30


class OmAiConversation(models.Model):
    """A conversation of one user with the assistant beside the records. Only
    that user reaches it, AI administrators included: the browser goes through
    the methods below, nothing is written directly."""
    _name = 'om.ai.conversation'
    _description = 'AI Conversation'
    _order = 'last_date desc, id desc'

    name = fields.Char(required=True, readonly=True)
    user_id = fields.Many2one('res.users', required=True, readonly=True, index=True, ondelete='cascade')
    last_date = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now, index=True)
    message_ids = fields.One2many('om.ai.conversation.message', 'conversation_id', readonly=True)

    def _check_own(self):
        """The record rules say the same: this also holds when they are bypassed."""
        self.env['om.ai']._ai_check_access()
        if not self.exists() or self.sudo().user_id != self.env.user:
            raise AccessError(self.env._('This conversation is not yours, or it was deleted.'))

    # ------------------------------------------------------------------
    # The panel
    # ------------------------------------------------------------------
    @api.model
    def panel_state(self):
        """Whether questions can be asked now, and the recent conversations."""
        self.env['om.ai']._ai_check_access()
        return {'problem': self._panel_problem(), 'conversations': self._recent()}

    @api.model
    def _panel_problem(self, company=None):
        """Why the assistant cannot answer now: paused, or no model set up."""
        engine = self.env['om.ai'].with_company(company or self.env.company)
        paused = engine._ai_pause_message()
        if paused:
            return paused
        try:
            engine._ai_get_model('chat')
        except UserError as error:
            return error.args[0]
        return False

    @api.model
    def _recent(self):
        conversations = self.search([('user_id', '=', self.env.uid)], limit=RECENT)
        return [{'id': conversation.id, 'name': conversation.name,
                 'date': fields.Datetime.to_string(conversation.last_date)} for conversation in conversations]

    @api.model
    def describe_screen(self, screen):
        """What the assistant would be given of this screen."""
        self.env['om.ai']._ai_check_access()
        info = self.env['om.ai.tool']._ai_screen_info(screen)
        if info['allowed']:
            shortcuts = self.env['om.ai.conversation.message']._shortcuts(info['type'])
            has_chatter = info['type'] == 'form' and 'message_ids' in self.env[screen['model']]._fields
            info['shortcuts'] = [{'code': code, 'label': values['label']} for code, values in shortcuts.items()
                                 if has_chatter or not values.get('needs_chatter')]
        return info

    @api.model
    def ask(self, question, screen=None, shortcut=None, conversation_id=None):
        """Queue a question; the answer comes with a notification."""
        self.env['om.ai']._ai_check_access()
        Message = self.env['om.ai.conversation.message']
        Tool = self.env['om.ai.tool']
        text = str(question or '').strip()[:MAX_QUESTION]
        info = None
        if screen:
            info = Tool._ai_screen_info(screen)
            if not info['allowed']:
                raise UserError(info['reason'])
            screen = Tool._ai_screen_clean(screen)
        if shortcut:
            shortcuts = Message._shortcuts(screen['type']) if screen else {}
            if shortcut not in shortcuts:
                raise UserError(self.env._('This shortcut needs a record or a list on the screen.'))
            text = text or shortcuts[shortcut]['label']
        if not text:
            raise UserError(self.env._('Type a question first.'))
        company = self._screen_company(screen)
        problem = self._panel_problem(company)
        if problem:
            raise UserError(problem)
        if conversation_id:
            conversation = self.browse(int(conversation_id))
            conversation._check_own()
        else:
            name = '%s: %s' % (text, info['name']) if shortcut and info else text
            conversation = self.sudo().create({'name': name.splitlines()[0][:80], 'user_id': self.env.uid})
        if conversation.sudo().message_ids.filtered(lambda message: message.state in ('pending', 'running')):
            raise UserError(self.env._('Wait for the answer, or stop it first.'))
        label = False
        if info:
            label = ('%s %s' if info['type'] == 'form' else '%s: %s') % (info['model_label'], info['name'])
        Message.sudo()._add_question(conversation, text, screen, shortcut, company, label)
        return conversation.with_user(self.env.user)._panel_data()

    @api.model
    def _screen_company(self, screen):
        """The limits, the pause and the models are those of the company of the
        record, when the user works in it now."""
        if screen and screen['type'] == 'form':
            record = self.env[screen['model']].browse(screen['res_id'])
            company = record['company_id'] if 'company_id' in record._fields else None
            if company and company._name == 'res.company' and company in self.env.companies:
                return company[:1]
        return self.env.company

    def open_conversation(self):
        self.ensure_one()
        self._check_own()
        return self._panel_data()

    def _panel_data(self):
        self.ensure_one()
        return {'id': self.id, 'name': self.name,
                'messages': [message._panel_data() for message in self.message_ids.sorted('id')]}

    def rename(self, name):
        self.ensure_one()
        self._check_own()
        name = ' '.join(str(name or '').split())[:80]
        if not name:
            raise UserError(self.env._('Give the conversation a name.'))
        self.sudo().name = name
        return self._recent()

    def remove(self):
        self._check_own()
        self.sudo().unlink()
        return self._recent()

    # ------------------------------------------------------------------
    # Housekeeping
    # ------------------------------------------------------------------
    @api.autovacuum
    def _gc_conversations(self):
        days = self.env['ir.config_parameter'].sudo().get_int('om_ai_assistant.keep_days', 90)
        if days > 0:
            self.sudo().search([('last_date', '<', fields.Datetime.now() - timedelta(days=days))],
                               limit=10000).unlink()
