from odoo import _
from odoo.exceptions import AccessError
from odoo.http import Controller, request, route


class OmAiEditor(Controller):

    @route('/om_ai/generate_text', type='json', auth='user')
    def generate_text(self, prompt, conversation_history=None):
        """Text for Write with AI in the editor: the answer text, or a UserError.
        Uses the company's default chat model."""
        if not request.env.user._is_internal():
            raise AccessError(_("Only internal users can use AI text generation."))
        messages = []
        for item in conversation_history or []:
            if isinstance(item, dict) and item.get('role') in ('system', 'user', 'assistant') and item.get('content'):
                messages.append({'role': item['role'], 'content': str(item['content'])})
        if not any(message['role'] == 'system' for message in messages):
            template = request.env['om.ai.prompt'].sudo().search([('code', '=', 'html_editor')], limit=1)
            messages = [m for m in template._render() if m['role'] == 'system'] + messages
        messages.append({'role': 'user', 'content': str(prompt or '')})
        result = request.env['om.ai']._ai_chat(messages, purpose='chat', feature='html_editor')
        return result['text']
