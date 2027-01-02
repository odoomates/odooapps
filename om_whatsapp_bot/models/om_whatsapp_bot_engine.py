import logging
import re
from ast import literal_eval

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools import is_whole, mentions, normalise, split_words

_logger = logging.getLogger(__name__)

# the steps the bot may go through without waiting for the customer
MAX_STEPS = 20
# what a button or a line of the bot sends back: omb:o:<choice>, omb:d:<kind>:<document>
KEY = 'omb:'
DEFAULT = re.compile(r'\|\|\|\s*(.*?)\s*\}\}')


class OmWhatsappBotEngine(models.AbstractModel):
    """ How a bot goes from step to step in one conversation. The one of a
    customer (``om.whatsapp.bot.conversation``) and the try-out of a user
    (``om.whatsapp.bot.try``) say, keep and hand over in their own way. """
    _name = 'om.whatsapp.bot.engine'
    _description = 'WhatsApp Bot Engine'

    bot_id = fields.Many2one('om.whatsapp.bot', required=True, ondelete='cascade', index=True)
    step_id = fields.Many2one(
        'om.whatsapp.bot.step', ondelete='set null', index='btree_not_null',
        help="Where the conversation is, or stopped.")
    state = fields.Selection([
        ('running', 'With the Bot'),
        ('done', 'Ended'),
        ('closed', 'Closed'),
        ('person', 'Handed Over'),
        ('left', 'Customer Left'),
        ('stopped', 'Opted Out'),
    ], default='running', required=True, index=True)
    answers = fields.Json('Answers Kept', copy=False)
    offered = fields.Json(copy=False)
    wrong_count = fields.Integer('Answers Not Understood', copy=False)
    handover_reason = fields.Char(copy=False)

    # ------------------------------------------------------------
    # WHAT THE CONVERSATION AND THE TRY-OUT DO IN THEIR OWN WAY
    # ------------------------------------------------------------

    def _bot_say(self, text, offered=None, step=None, file=None):
        """ Say ``text``, with the choices ``offered`` and the ``file``
        (name, content). """
        raise NotImplementedError

    def _bot_partner(self):
        """ The contact the customer is for certain, or none. """
        raise NotImplementedError

    def _bot_identify(self, step):
        """ The customer is not known for certain, and ``step`` needs them:
        ask for what tells who they are.

        :return: whether the bot now waits for an answer
        """
        return False

    def _bot_identity_answer(self, text):
        """ The customer answered what ``_bot_identify`` asked.

        :return: True once they are known, False when the bot goes on
            asking, None when they asked nothing or it is over
        """
        return None

    def _bot_is_open(self):
        return self.bot_id._is_open()

    def _bot_call_person(self, reason, users):
        """ A person takes over: tell ``users``. """

    def _bot_keep_answer(self, step, shown):
        """ Keep the answer to a question. """

    def _bot_send_template(self, template):
        raise NotImplementedError

    # ------------------------------------------------------------
    # GOING FROM STEP TO STEP
    # ------------------------------------------------------------

    def _bot_start(self, step=None):
        self.ensure_one()
        bot = self.bot_id
        self.write({'state': 'running', 'answers': {}, 'offered': False, 'wrong_count': 0, 'handover_reason': False})
        if not self._bot_is_open():
            if bot.closed_text:
                self._bot_say(self._bot_render(bot, 'closed_text'))
            if not bot.closed_continue:
                self.state = 'closed'
                return
        self._bot_go(step or bot._first_step())

    def _bot_go(self, step):
        """ Do ``step`` and the ones after it, until one waits for the
        customer or ends the conversation. """
        self.ensure_one()
        for _count in range(MAX_STEPS):
            if not step:
                self._bot_hand_over(self.env._("the step %(step)s leads nowhere", step=self.step_id.name or '-'))
                return
            self.write({'step_id': step.id, 'offered': False, 'wrong_count': 0})
            step = getattr(self, f'_bot_step_{step.kind}')(step)
            if step is None or self.state != 'running':
                return
        self._bot_hand_over(self.env._("the bot went round without waiting for the customer"))

    def _bot_render(self, record, name):
        """ A text of the bot for this customer: the fields of their contact,
        when it is certain, then what they answered. What a customer wrote is
        put in last, as it is: it is never a placeholder. """
        text = record[name] or ''
        if '{{' in text:
            partner = self._bot_partner()
            # the spaces around the word for an unknown customer are not part of it
            text = record._render_template(DEFAULT.sub(r'|||\1}}', text), 'res.partner', [partner.id])[partner.id] or ''
        for key, answer in (self.answers or {}).items():
            text = text.replace(f'[[{key}]]', answer['shown'])
        return text.strip()

    @api.model
    def _bot_file(self, step):
        return (step.file_name or step.name, bytes(step.file)) if step.file else None

    def _bot_step_message(self, step):
        self._bot_say(self._bot_render(step, 'text'), step=step, file=self._bot_file(step))
        return step.next_step_id

    def _bot_step_menu(self, step, before=''):
        offered = [{
            'key': f'{KEY}o:{option.id}', 'title': option.name,
            'description': option.description or '' if step.menu_kind == 'list' else '',
        } for option in step.option_ids]
        if not offered:
            return step.browse()
        self.offered = offered
        file = None if before else self._bot_file(step)
        if file:
            self._bot_say('', step=step, file=file)
        self._bot_say('\n\n'.join(filter(None, [before, self._bot_render(step, 'text')])), offered=offered, step=step)
        return None

    def _bot_step_question(self, step):
        self._bot_say(self._bot_render(step, 'text'), step=step, file=self._bot_file(step))
        return None

    def _bot_step_condition(self, step):
        return step.next_step_id if self._bot_condition_holds(step) else step.no_step_id

    def _bot_condition_holds(self, step):
        if step.condition_kind == 'open':
            return self._bot_is_open()
        if step.condition_kind == 'answer':
            answer = (self.answers or {}).get(step.question_id.answer_name) or {}
            return step._condition_holds(answer.get('value'))
        partner = self._bot_partner()
        if step.condition_kind == 'known':
            return bool(partner)
        return bool(partner and partner.filtered_domain(literal_eval(step.contact_domain or '[]')))

    def _bot_step_template(self, step):
        """ A template speaks of the contact: never sent to a customer who
        may be another one. """
        if step.template_id and self._bot_partner():
            self._bot_send_template(step.template_id)
        return step.next_step_id

    def _bot_step_handover(self, step):
        self._bot_hand_over(self.env._("the customer chose it: %(step)s", step=step.name), step)

    def _bot_step_end(self, step):
        self._bot_say(self._bot_render(step, 'text'), step=step, file=self._bot_file(step))
        self.state = 'done'

    def _bot_hand_over(self, reason, step=None, silent=False):
        """ A person answers from now on; ``silent``: without telling the
        customer. """
        self.ensure_one()
        bot = self.bot_id
        self.write({'state': 'person', 'handover_reason': reason, 'offered': False})
        if not silent:
            try:
                text = self._bot_render(step, 'text') if step and step.text else self._bot_render(bot, 'handover_text')
            except UserError:
                _logger.warning("The hand over message of the WhatsApp bot %s cannot be made", bot.name)
                text = ''
            if text:
                self._bot_say(text, step=step)
        self._bot_call_person(reason, step.user_ids if step and step.user_ids else bot.handover_user_ids)

    # ------------------------------------------------------------
    # THE DOCUMENTS OF THE CUSTOMER, AND OF NOBODY ELSE
    # ------------------------------------------------------------

    def _bot_documents(self, step):
        """ The last documents of the customer: none unless they are known for
        certain. Looked for again each time one is shown, never taken from
        what WhatsApp sends back. """
        partner = self._bot_partner()
        if not partner or not step.document_kind:
            return None
        return step._documents(partner)

    def _bot_step_document(self, step):
        documents = self._bot_documents(step)
        if documents is None:
            if self._bot_identify(step):
                return None
            if self.state != 'running':
                return None
            if step.unknown_step_id:
                return step.unknown_step_id
            self._bot_hand_over(self.env._("the customer is not known for certain: %(step)s", step=step.name))
            return None
        if not documents:
            self._bot_say(self._bot_render(step, 'document_none_text'), step=step)
            return step.next_step_id
        if len(documents) == 1:
            self._bot_show_document(step, documents)
            return step.next_step_id
        self._bot_offer_documents(step, documents)
        return None

    def _bot_offer_documents(self, step, documents, before=''):
        offered = []
        for document in documents:
            values = step._document_values(document)
            offered.append({'key': f'{KEY}d:{step.document_kind}:{document.id}', 'title': values['title'],
                            'description': values['description']})
        self.offered = offered
        text = self._bot_render(step, 'text') or self.env._("Which one?")
        self._bot_say('\n\n'.join(filter(None, [before, text])), offered=offered, step=step)

    def _bot_show_document(self, step, document):
        values = step._document_values(document)
        lines = [f"*{values['title']}*", values['description'], *values.get('lines', [])]
        if step.document_link and (link := step._document_link(document)):
            lines.append(link)
        self._bot_say('\n'.join(filter(None, lines)), step=step,
                      file=self._bot_document_file(step, document) if step.document_pdf else None)

    def _bot_document_file(self, step, document):
        try:
            with self.env.cr.savepoint():
                return step._document_pdf(document)
        except UserError as error:
            _logger.warning("WhatsApp bot: the PDF of %s cannot be made: %s", document, error)
            return None

    # ------------------------------------------------------------
    # WHAT THE CUSTOMER ANSWERS
    # ------------------------------------------------------------

    def _bot_wants_person(self, text):
        """ The words for a person, anywhere in a message; alone in the
        answer to a question, which may be about anything. """
        words = split_words(self.bot_id.handover_words)
        step = self.step_id
        free = step.kind == 'question' or (step.kind == 'document' and not self.offered)
        return is_whole(text, words) or (not free and mentions(text, words))

    def _bot_receive(self, text, key=False):
        """ The customer wrote ``text``, or tapped the choice ``key``. """
        self.ensure_one()
        if key:
            return self._bot_tapped(key)
        if self._bot_wants_person(text):
            return self._bot_hand_over(self.env._("the customer asked for a person"))
        step = self.step_id
        if not step:
            # the step was deleted meanwhile
            return self._bot_start()
        if step.kind == 'document' and not self.offered:
            known = self._bot_identity_answer(text)
            if known:
                return self._bot_go(step)
            if known is False or self.state != 'running':
                return None
        if step.kind == 'question':
            if (answer := step._parse_answer(text)) is not None:
                value, shown = answer
                self.answers = {**(self.answers or {}), step.answer_name: {'value': value, 'shown': shown}}
                self._bot_keep_answer(step, shown)
                return self._bot_go(step.next_step_id)
        elif choice := self._bot_match(text):
            return self._bot_tapped(choice['key'])
        return self._bot_not_understood()

    def _bot_match(self, text):
        """ The choice offered that ``text`` is: its name or its words, its
        place, else the only one the message speaks of. """
        offered = self.offered or []
        text = normalise(text)
        if not text or not offered:
            return None
        words = {item['key']: [normalise(item['title'])] for item in offered}
        for option in self.step_id.option_ids:
            if (key := f'{KEY}o:{option.id}') in words:
                words[key] += split_words(option.words)
        for item in offered:
            if text in words[item['key']]:
                return item
        if text.isdecimal():
            return offered[int(text) - 1] if 0 < int(text) <= len(offered) else None
        spoken = [item for item in offered if mentions(text, words[item['key']])]
        return spoken[0] if len(spoken) == 1 else None

    def _bot_tapped(self, key):
        """ A choice, of the last menu or of one further up in the chat. """
        _prefix, sort, rest = (key.split(':', 2) + ['', ''])[:3]
        if sort == 'o':
            option = self._bot_option(rest, self.bot_id)
            if option:
                return self._bot_choose(option)
        elif sort == 'd':
            kind, _sep, document_id = rest.partition(':')
            step = self.step_id
            if step.kind != 'document' or step.document_kind != kind:
                step = self.bot_id.step_ids.filtered(lambda s: s.kind == 'document' and s.document_kind == kind)[:1]
            documents = self._bot_documents(step) if step else None
            document = documents.filtered(lambda d: str(d.id) == document_id) if documents else None
            if document:
                self.write({'step_id': step.id, 'offered': False, 'wrong_count': 0})
                self._bot_show_document(step, document)
                return self._bot_go(step.next_step_id)
        return self._bot_not_understood()

    @api.model
    def _bot_option(self, option_id, bots):
        """ The choice of one of ``bots`` with the id WhatsApp sent back. """
        option = self.env['om.whatsapp.bot.option'].browse(int(option_id)).exists() if option_id.isdecimal() else \
            self.env['om.whatsapp.bot.option']
        return option if option.step_id.bot_id in bots and option.step_id.kind == 'menu' else option.browse()

    def _bot_choose(self, option):
        if option.next_step_id:
            return self._bot_go(option.next_step_id)
        return self._bot_hand_over(self.env._("the choice %(choice)s leads nowhere", choice=option.name))

    def _bot_not_understood(self):
        step, bot = self.step_id, self.bot_id
        self.wrong_count += 1
        if bot.wrong_limit > 0 and self.wrong_count >= bot.wrong_limit:
            return self._bot_hand_over(self.env._("%(count)s answers not understood", count=self.wrong_count))
        sorry = self._bot_render(step, 'error_text') or self._bot_render(bot, 'fallback_text')
        if step.kind == 'menu':
            self._bot_step_menu(step, before=sorry)
        elif step.kind == 'document' and self.offered and (documents := self._bot_documents(step)):
            self._bot_offer_documents(step, documents, before=sorry)
        else:
            self._bot_say(sorry, step=step)
        return None
