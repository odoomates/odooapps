import re
from ast import literal_eval

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..tools import normalise, parse_date, parse_number, split_words
from .om_whatsapp_bot import OPTOUT_WORDS

# the limits of WhatsApp: a menu is three buttons, or a list of ten lines
MAX_BUTTONS, MAX_LINES = 3, 10
MAX_BUTTON_TITLE, MAX_LINE_TITLE, MAX_LINE_DESCRIPTION = 20, 24, 72
MAX_MENU_TEXT, MAX_TEXT = 1024, 4096
# an address of a contact is the contact, another contact of their company is not
ADDRESS_TYPES = ('delivery', 'invoice', 'other')
ANSWER_NAME = re.compile(r'[a-z][a-z0-9_]*')


class OmWhatsappBotStep(models.Model):
    """ One thing the bot does: say something, ask, choose a way, show the
    documents of the customer, call a person. """
    _name = 'om.whatsapp.bot.step'
    _inherit = ['mail.render.mixin']
    _description = 'WhatsApp Bot Step'
    _order = 'bot_id, sequence, id'

    _unrestricted_rendering = True

    name = fields.Char(required=True, copy=True)
    sequence = fields.Integer(default=10)
    bot_id = fields.Many2one('om.whatsapp.bot', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='bot_id.company_id')
    kind = fields.Selection([
        ('message', 'Message'),
        ('menu', 'Menu'),
        ('question', 'Question'),
        ('condition', 'Condition'),
        ('document', 'Documents of the Customer'),
        ('template', 'WhatsApp Template'),
        ('handover', 'Hand Over to a Person'),
        ('end', 'End'),
    ], string='Type', required=True, default='message')
    text = fields.Text(
        translate=True,
        help="{{ object.name }} is the name of the contact, {{ object.name ||| dear customer }} with a word for the "
             "customers Odoo does not know, [[answer]] what the customer answered to a question.")
    file = fields.Binary('Picture or File', attachment=True)
    file_name = fields.Char()
    next_step_id = fields.Many2one(
        'om.whatsapp.bot.step', string='Then', copy=False, ondelete='set null', index='btree_not_null',
        domain="[('bot_id', '=', bot_id)]")
    error_text = fields.Text(
        'When Not Understood', translate=True, help="Empty: the message of the bot.")

    # ---- menu
    menu_kind = fields.Selection(
        [('buttons', 'Buttons (up to 3)'), ('list', 'List (up to 10)')], string='Shown As', default='buttons')
    list_button = fields.Char('Button of the List', size=MAX_BUTTON_TITLE, translate=True,
                              default=lambda self: self.env._("Choose"))
    option_ids = fields.One2many('om.whatsapp.bot.option', 'step_id', string='Choices', copy=True)

    # ---- question
    answer_type = fields.Selection([
        ('text', 'Text'), ('number', 'Number'), ('email', 'Email'), ('date', 'Date')], default='text')
    answer_name = fields.Char(
        help="Small letters, digits and _. [[order_number]] shows the answer named order_number in the "
                            "next texts.")

    # ---- condition
    condition_kind = fields.Selection([
        ('answer', 'An answer'),
        ('known', 'The customer is recognised'),
        ('open', 'Within the opening hours'),
        ('contact', 'The contact matches a filter'),
    ], string='Look At', default='answer')
    question_id = fields.Many2one(
        'om.whatsapp.bot.step', string='Answer To', copy=False, ondelete='set null', index='btree_not_null',
        domain="[('bot_id', '=', bot_id), ('kind', '=', 'question')]")
    operator = fields.Selection([
        ('=', 'is'), ('!=', 'is not'), ('contains', 'contains'), ('>', 'is more than'), ('<', 'is less than'),
        ('set', 'was given'),
    ], default='=')
    value = fields.Char()
    contact_domain = fields.Char('Filter', default='[]')
    no_step_id = fields.Many2one(
        'om.whatsapp.bot.step', string='Otherwise', copy=False, ondelete='set null', index='btree_not_null',
        domain="[('bot_id', '=', bot_id)]")

    # ---- documents: bridges add the kinds of documents
    document_kind = fields.Selection([], string='Documents')
    document_limit = fields.Integer('At Most', default=5, help="The last documents, up to 10.")
    document_link = fields.Boolean('Link to the Portal', default=True)
    document_pdf = fields.Boolean('PDF')
    document_none_text = fields.Text(
        'Without Any', translate=True, default=lambda self: self.env._("We found nothing for you."))
    unknown_step_id = fields.Many2one(
        'om.whatsapp.bot.step', string='Customer Not Recognised', copy=False, ondelete='set null',
        index='btree_not_null', domain="[('bot_id', '=', bot_id)]", help="Empty: a person takes over.")

    template_id = fields.Many2one(
        'om.whatsapp.template', ondelete='set null', domain="[('model', '=', 'res.partner')]",
        help="A WhatsApp template for contacts. It is sent only to a customer who is recognised.")
    user_ids = fields.Many2many(
        'res.users', 'om_whatsapp_bot_step_users_rel', string='People', domain="[('share', '=', False)]",
        help="Told about the conversation. Empty: the people of the bot.")
    leads_to = fields.Char(compute='_compute_leads_to')

    _document_limit_range = models.Constraint(
        'CHECK (document_limit IS NULL OR document_limit BETWEEN 1 AND 10)', 'Between 1 and 10 documents.')

    def _compute_render_model(self):
        self.render_model = 'res.partner'

    @api.model
    def _link_fields(self):
        return ['next_step_id', 'no_step_id', 'unknown_step_id', 'question_id']

    @api.model
    def name_create(self, name):
        """ A step named in the way of another one is made at once, to fill
        in later. """
        step = self.create({'name': name})
        return step.id, step.display_name

    @api.depends('kind', 'next_step_id', 'no_step_id', 'unknown_step_id', 'option_ids.next_step_id')
    def _compute_leads_to(self):
        for step in self:
            step.leads_to = ', '.join(step._next_steps().mapped('name')) or False

    def _next_steps(self):
        """ Where the bot may go from these steps. """
        steps = self.browse()
        for step in self:
            if step.kind == 'menu':
                steps |= step.option_ids.next_step_id
            elif step.kind == 'condition':
                steps |= step.next_step_id | step.no_step_id
            elif step.kind == 'document':
                steps |= step.next_step_id | step.unknown_step_id
            elif step.kind not in ('handover', 'end'):
                steps |= step.next_step_id
        return steps

    def _always_waits(self):
        """ Whether the bot always stops here, for the customer or for good. """
        self.ensure_one()
        return self.kind in ('menu', 'question', 'handover', 'end')

    # ------------------------------------------------------------
    # CHECKS
    # ------------------------------------------------------------

    @api.constrains('bot_id', 'next_step_id', 'no_step_id', 'unknown_step_id', 'question_id')
    def _check_same_bot(self):
        for step in self:
            if any(step[name].bot_id != step.bot_id for name in self._link_fields() if step[name]):
                raise ValidationError(self.env._("%(step)s: a step leads to the steps of its own bot.", step=step.name))

    @api.constrains('kind', 'text', 'menu_kind', 'option_ids', 'list_button')
    def _check_limits(self):
        for step in self:
            limit = MAX_MENU_TEXT if step.kind == 'menu' else MAX_TEXT
            if len(step.text or '') > limit:
                raise ValidationError(self.env._(
                    "%(step)s: the text has %(count)s characters, WhatsApp takes %(limit)s.",
                    step=step.name, count=len(step.text), limit=limit))
            if step.kind == 'menu':
                step.option_ids._check_option_limits()
                allowed = MAX_LINES if step.menu_kind == 'list' else MAX_BUTTONS
                if len(step.option_ids) > allowed:
                    raise ValidationError(self.env._(
                        "%(step)s: WhatsApp shows at most %(limit)s choices this way.", step=step.name, limit=allowed))

    @api.constrains('kind', 'answer_name')
    def _check_answer_name(self):
        for step in self.filtered(lambda s: s.kind == 'question' and s.answer_name):
            if not ANSWER_NAME.fullmatch(step.answer_name):
                raise ValidationError(self.env._(
                    "%(step)s: the name of the answer has small letters, digits and _ only.", step=step.name))

    @api.constrains('template_id')
    def _check_template(self):
        for step in self:
            if step.template_id and step.template_id.model != 'res.partner':
                raise ValidationError(self.env._("%(step)s: the template must be one for contacts.", step=step.name))

    def _problems(self):
        """ What is missing for this step to work. """
        self.ensure_one()
        problems = []
        said = self.text or (self.kind == 'message' and self.file)
        if self.kind in ('message', 'menu', 'question') and not said:
            problems.append(self.env._("it has nothing to say."))
        if self.kind in ('message', 'question', 'document', 'template') and not self.next_step_id:
            problems.append(self.env._("it leads nowhere. Choose the next step, or a step of the type End."))
        if self.kind == 'menu':
            if not self.option_ids:
                problems.append(self.env._("the menu has no choice."))
            problems += [self.env._("the choice %(choice)s leads nowhere.", choice=option.name)
                         for option in self.option_ids if not option.next_step_id]
        elif self.kind == 'question' and not self.answer_name:
            problems.append(self.env._("the answer has no name."))
        elif self.kind == 'condition':
            if not self.next_step_id or not self.no_step_id:
                problems.append(self.env._("choose a step for both outcomes."))
            if self.condition_kind == 'answer':
                problems += self._condition_problems()
            elif self.condition_kind == 'contact' and not self._contact_domain_valid():
                problems.append(self.env._("the filter cannot be read: use plain values, no dates relative to today."))
            elif self.condition_kind == 'open' and not self.bot_id.calendar_id:
                problems.append(self.env._("the bot has no opening hours."))
        elif self.kind == 'document' and not self.document_kind:
            problems.append(self.env._("choose the documents to show."))
        elif self.kind == 'template' and not self.template_id:
            problems.append(self.env._("choose a template."))
        return problems

    def _contact_domain_valid(self):
        try:
            self.env['res.partner'].browse().filtered_domain(literal_eval(self.contact_domain or '[]'))
            return True
        except Exception:
            return False

    def _condition_problems(self):
        if not self.question_id:
            return [self.env._("choose the question to look at.")]
        if self.operator != 'set' and self._typed(self.value, self.question_id.answer_type) is None:
            return [self.env._("the value does not fit the answers of %(question)s.", question=self.question_id.name)]
        return []

    # ------------------------------------------------------------
    # ANSWERS
    # ------------------------------------------------------------

    def _parse_answer(self, text):
        """ (the value kept, as shown in the texts), or None when ``text`` is
        no answer to this question. """
        self.ensure_one()
        value = self._typed(text, self.answer_type)
        if value is None:
            return None
        if self.answer_type == 'number':
            return value, f'{value:.10g}'
        if self.answer_type == 'date':
            return value.isoformat(), value.strftime(self._lang().date_format)
        return value, value

    def _lang(self):
        return self.env['res.lang']._get_data(code=self.env.lang or 'en_US') or self.env['res.lang']._get_data(
            code='en_US')

    def _typed(self, text, answer_type):
        text = (text or '').strip()
        if answer_type == 'number':
            return parse_number(text, self._lang().thousands_sep)
        if answer_type == 'date':
            return parse_date(text, self._lang().date_format or '%d/%m/%Y')
        if answer_type == 'email':
            # the address itself: "mine is a@b.com" is asked again rather than guessed
            return text.lower() if re.fullmatch(r'[^\s@,;<>"]+@[^\s@,;<>"]+\.[^\s@,;<>".]{2,}', text) else None
        return text[:MAX_TEXT] or None

    def _condition_holds(self, value):
        """ Whether the answer ``value``, as kept, fulfils this condition. """
        self.ensure_one()
        given = value is not None and value is not False and value != ''
        if self.operator == 'set' or not given:
            return given if self.operator == 'set' else self.operator == '!='
        answer_type = self.question_id.answer_type
        expected = self._typed(self.value, answer_type)
        if answer_type == 'date':
            expected = expected and expected.isoformat()
        if self.operator == 'contains':
            return normalise(self.value) in normalise(str(value))
        if answer_type in ('text', 'email'):
            value, expected = normalise(value), normalise(expected)
        if expected is None:
            return False
        return {
            '=': value == expected, '!=': value != expected, '>': value > expected, '<': value < expected,
        }[self.operator]

    # ------------------------------------------------------------
    # DOCUMENTS: a bridge adds its kind to ``document_kind``, and
    # ``_documents_<kind>``, ``_document_values_<kind>``...
    # ------------------------------------------------------------

    def _documents(self, partner):
        """ The last documents of ``partner``: theirs, and the ones of their
        delivery and invoice addresses. Not the ones of their company, nor of
        the other contacts of it. """
        self.ensure_one()
        partners = partner | partner.child_ids.filtered(lambda p: p.type in ADDRESS_TYPES)
        return getattr(self, f'_documents_{self.document_kind}')(partners)[:self.document_limit or 5]

    def _document_values(self, document):
        """ {'title': the number, 'description': date, status and amount in a
        line, 'lines': more lines shown with the document alone}. """
        return getattr(self, f'_document_values_{self.document_kind}')(document)

    def _document_link(self, document):
        """ Where the customer sees the document, or False. """
        link = getattr(self, f'_document_link_{self.document_kind}', None)
        return link(document) if link else False

    def _document_pdf(self, document):
        """ (name, content) of the PDF, or None. """
        pdf = getattr(self, f'_document_pdf_{self.document_kind}', None)
        return pdf(document) if pdf else None

    @api.model
    def _report_pdf(self, report, document):
        content, _format = self.env['ir.actions.report']._render_qweb_pdf(report, document.ids)
        return f"{document.display_name.replace('/', '-')}.pdf", content


class OmWhatsappBotOption(models.Model):
    """ A choice of a menu. """
    _name = 'om.whatsapp.bot.option'
    _description = 'WhatsApp Bot Choice'
    _order = 'step_id, sequence, id'

    step_id = fields.Many2one('om.whatsapp.bot.step', required=True, ondelete='cascade', index=True)
    bot_id = fields.Many2one(related='step_id.bot_id')
    sequence = fields.Integer(default=10)
    name = fields.Char('Choice', required=True, translate=True, copy=True)
    description = fields.Char(translate=True, help="Shown under the choice, in a list only.")
    words = fields.Char('Also Understood', translate=True, help="Between commas: other words for this choice.")
    next_step_id = fields.Many2one(
        'om.whatsapp.bot.step', string='Then', copy=False, ondelete='set null', index='btree_not_null',
        domain="[('bot_id', '=', bot_id)]")

    @api.model
    def _link_fields(self):
        return ['next_step_id']

    @api.constrains('name', 'description', 'words', 'step_id', 'next_step_id')
    def _check_option_limits(self):
        optout = set(split_words(OPTOUT_WORDS))
        for step in self.step_id:
            shown_as_list = step.menu_kind == 'list'
            limit = MAX_LINE_TITLE if shown_as_list else MAX_BUTTON_TITLE
            names = []
            for option in step.option_ids:
                if option.next_step_id and option.next_step_id.bot_id != step.bot_id:
                    raise ValidationError(self.env._(
                        "%(step)s: a step leads to the steps of its own bot.", step=step.name))
                if len(option.name) > limit:
                    raise ValidationError(self.env._(
                        "%(choice)s: WhatsApp takes %(limit)s characters for a choice shown this way.",
                        choice=option.name, limit=limit))
                if len(option.description or '') > MAX_LINE_DESCRIPTION:
                    raise ValidationError(self.env._(
                        "%(choice)s: WhatsApp takes %(limit)s characters for a description.",
                        choice=option.name, limit=MAX_LINE_DESCRIPTION))
                words = [normalise(option.name), *split_words(option.words)]
                if not words[0] or any(word.isdigit() for word in words):
                    raise ValidationError(self.env._(
                        "%(choice)s: a choice needs words, numbers are the place of a choice in the menu.",
                        choice=option.name))
                if taken := optout.intersection(words):
                    raise ValidationError(self.env._(
                        "%(words)s: customers write this to get no more messages, the bot does not answer it.",
                        words=', '.join(sorted(taken))))
                names += set(words)
            if len(names) != len(set(names)):
                raise ValidationError(self.env._("%(step)s: two choices have the same name or words.", step=step.name))
