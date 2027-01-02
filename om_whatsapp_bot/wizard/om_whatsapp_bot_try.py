from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError


class OmWhatsappBotTry(models.TransientModel):
    """ Talk to a bot in Odoo, as a customer: nothing is sent, nobody is
    told, and the documents are the ones the user may read. """
    _name = 'om.whatsapp.bot.try'
    _inherit = ['om.whatsapp.bot.engine']
    _description = 'Try a WhatsApp Bot'

    partner_id = fields.Many2one('res.partner', string='As', help="Empty: a customer Odoo does not know.")
    time = fields.Selection(
        [('now', 'Now'), ('open', 'Within the opening hours'), ('closed', 'Outside the opening hours')],
        string='At', default='now', required=True)
    message = fields.Char()
    lines = fields.Json(default=list)
    transcript = fields.Html(compute='_compute_transcript', sanitize=False)
    choice_ids = fields.One2many('om.whatsapp.bot.try.choice', 'try_id')

    def _action_open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Try %s", self.bot_id.name),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(False, 'form')],
            'target': 'new',
        }

    @api.depends('lines')
    def _compute_transcript(self):
        for record in self:
            record.transcript = Markup().join(record._bubble(line) for line in record.lines or [])

    @api.model
    def _bubble(self, line):
        side = {'customer': 'text-end', 'note': 'text-center'}.get(line['from'], 'text-start')
        color = {'customer': 'text-bg-success', 'note': 'text-muted fst-italic'}.get(line['from'], 'text-bg-light')
        body = escape(line['text']).replace('\n', Markup('<br/>'))
        if line.get('file'):
            body = Markup('<b>[%s]</b> ') % line['file'] + body
        choices = Markup().join(
            Markup('<br/>%s. %s%s') % (
                place, item['title'], f" - {item['description']}" if item.get('description') else '')
            for place, item in enumerate(line.get('offered') or [], start=1))
        return Markup(
            '<div class="%s mb-2"><div class="d-inline-block text-start rounded px-3 py-2 %s">%s%s</div></div>'
        ) % (side, color, body, choices)

    # ------------------------------------------------------------
    # THE CHAT
    # ------------------------------------------------------------

    def _in_lang(self):
        return self.with_context(
            lang=self.partner_id.lang or self.bot_id.company_id.partner_id.lang or self.env.lang)

    def action_restart(self):
        self.ensure_one()
        self.write({'lines': [], 'message': False})
        self._in_lang()._bot_start()
        return self._show()

    def action_send(self):
        self.ensure_one()
        text = (self.message or '').strip()
        self.message = False
        return self._customer_says(text) if text else self._show()

    def _customer_says(self, text, key=False):
        self.lines = [*(self.lines or []), {'from': 'customer', 'text': text}]
        chat = self._in_lang()
        if self.state == 'running' and self.step_id:
            chat._bot_receive(text, key)
        else:
            chat._bot_start()
        return self._show()

    def _show(self):
        self.choice_ids.unlink()
        self.choice_ids = [fields.Command.create({'key': item['key'], 'name': item['title']})
                           for item in self.offered or []]
        return self._action_open()

    def _note(self, text):
        self.lines = [*(self.lines or []), {'from': 'note', 'text': text}]

    # ------------------------------------------------------------
    # THE ENGINE, FOR A USER
    # ------------------------------------------------------------

    def _bot_say(self, text, offered=None, step=None, file=None):
        if not text and not file:
            return
        self.lines = [*(self.lines or []), {
            'from': 'bot', 'text': text, 'offered': offered or [], 'file': file[0] if file else False}]

    def _bot_partner(self):
        return self.partner_id

    def _bot_is_open(self):
        return super()._bot_is_open() if self.time == 'now' else self.time == 'open'

    def _bot_documents(self, step):
        try:
            return super()._bot_documents(step)
        except AccessError:
            self._note(self.env._("You may not read these documents: the customer would see theirs."))
            return self.env['res.partner']

    def _bot_document_file(self, step, document):
        return f"{document.display_name.replace('/', '-')}.pdf", b''

    def _bot_call_person(self, reason, users):
        users = users or self.bot_id.account_ids.user_ids
        self._note(self.env._("Handed over to %(users)s: %(reason)s",
                              users=', '.join(users.mapped('name')) or self.env._("the users of the account"),
                              reason=reason))

    def _bot_send_template(self, template):
        self._bot_say(template._om_whatsapp_render_body(self.partner_id.ids)[self.partner_id.id])


class OmWhatsappBotTryChoice(models.TransientModel):
    _name = 'om.whatsapp.bot.try.choice'
    _description = 'Choice in the Try of a WhatsApp Bot'

    try_id = fields.Many2one('om.whatsapp.bot.try', required=True, ondelete='cascade')
    key = fields.Char(required=True)
    name = fields.Char(required=True)

    def action_choose(self):
        self.ensure_one()
        return self.try_id._customer_says(self.name, self.key)
