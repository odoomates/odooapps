import re
from urllib.parse import quote, urlsplit

from odoo import api, fields, models
from odoo.exceptions import UserError

# the button types of Odoo, as Meta names them
META_TYPES = {'quick_reply': 'QUICK_REPLY', 'url': 'URL', 'phone': 'PHONE_NUMBER', 'copy_code': 'COPY_CODE',
              'request_phone': 'REQUEST_CONTACT_INFO'}
# the buttons whose label WhatsApp writes itself
NO_LABEL = ('copy_code', 'request_phone')
# the limits of Meta
MAX_BUTTONS = 10
MAX_PER_TYPE = {'url': 2, 'phone': 1, 'copy_code': 1, 'request_phone': 1}
MAX_TEXT = 25
MAX_URL = 2000
MAX_PHONE = 20
MAX_CODE = 20
MAX_KEY = 128

EXPRESSION = re.compile(r'\{\{\s*(.+?)\s*\}\}')
# {{ '1' }}: a field of a template made in Meta, still to choose in Odoo
PLACEHOLDER = re.compile(r"^'\d*'$")


class OmWhatsappTemplateButton(models.Model):
    """ A button under a template of Meta: a quick reply, a link, a call, a
    code to copy or the phone number of the customer. A link may end with a field, and a code may be one. """
    _name = 'om.whatsapp.template.button'
    _description = 'WhatsApp Template Button'
    _order = 'sequence, id'

    template_id = fields.Many2one('om.whatsapp.template', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    type = fields.Selection([
        ('quick_reply', 'Quick Reply'),
        ('url', 'Link'),
        ('phone', 'Call'),
        ('copy_code', 'Copy Code'),
        ('request_phone', 'Ask for the Phone Number'),
        ('other', 'Made in Meta'),
    ], required=True, default='quick_reply')
    text = fields.Char('Label', help="At most 25 characters. WhatsApp writes the one of Copy Code and of Ask for the "
                                "Phone Number itself.")
    value = fields.Char(
        'Link, Number or Code',
        help="Link: https://..., which may end with one field: https://example.com/orders/{{ object.name }}. "
             "Call: the number, with its country code. Copy Code: the code, or a field: {{ object.ref }}.")
    sample = fields.Char(help="An example of the field, for the review of Meta.")
    key = fields.Char(
        help="Quick reply: what Odoo receives when the customer taps it, for automation rules. Empty: its label.")
    meta_type = fields.Char('Type in Meta', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        templates = self.env['om.whatsapp.template'].browse(
            {vals['template_id'] for vals in vals_list if vals.get('template_id')})
        with templates._meta_watch_changes():
            return super().create(vals_list)

    def write(self, vals):
        with self.template_id._meta_watch_changes():
            return super().write(vals)

    def unlink(self):
        with self.template_id._meta_watch_changes():
            return super().unlink()

    def _expression(self):
        """ The field of the value, or False. """
        self.ensure_one()
        match = EXPRESSION.search(self.value or '') if self.type in ('url', 'copy_code') else None
        return match.group(1) if match else False

    def _url_base(self):
        """ The fixed part of a link, before its field. """
        self.ensure_one()
        return EXPRESSION.sub('', self.value or '').strip()

    def _label(self):
        self.ensure_one()
        if self.type == 'copy_code':
            return self.text or self.env._("Copy offer code")
        if self.type == 'request_phone':
            return self.env._("Share phone number")
        return self.text or self.meta_type or ''

    def _meta_signature(self):
        """ What Meta approves of the button: not the code, the key, nor the
        field at the end of the link. """
        self.ensure_one()
        if self.type == 'quick_reply':
            return ('QUICK_REPLY', self.text, '')
        if self.type == 'url':
            return ('URL', self.text, self._url_base() + ('{{1}}' if self._expression() else ''))
        if self.type == 'phone':
            return ('PHONE_NUMBER', self.text, re.sub(r'\D', '', self.value or ''))
        if self.type == 'copy_code':
            return ('COPY_CODE', '', '')
        if self.type == 'request_phone':
            return ('REQUEST_CONTACT_INFO', '', '')
        return (self.meta_type, self.text or '', '')

    @api.model
    def _meta_signature_of(self, data):
        """ The signature of a button as Meta gives it. """
        kind = data.get('type')
        if kind == 'URL':
            return (kind, data.get('text'), re.sub(r'\{\{\s*1\s*\}\}', '{{1}}', data.get('url') or ''))
        if kind == 'PHONE_NUMBER':
            return (kind, data.get('text'), re.sub(r'\D', '', data.get('phone_number') or ''))
        if kind in ('COPY_CODE', 'REQUEST_CONTACT_INFO'):
            return (kind, '', '')
        return (kind, data.get('text') or '', '')

    # ------------------------------------------------------------
    # SUBMIT
    # ------------------------------------------------------------

    def _meta_check(self):
        """ Refuse what Meta refuses, with what to change. """
        buttons = self.sorted(lambda b: (b.sequence, b.id))
        if not buttons:
            return
        if buttons.template_id.meta_category == 'AUTHENTICATION':
            raise UserError(self.env._(
                "Meta makes the button of an authentication template itself: remove the buttons, or choose another "
                "category."))
        if len(buttons) > MAX_BUTTONS:
            raise UserError(self.env._("Meta takes %(count)s buttons at most.", count=MAX_BUTTONS))
        labels = dict(self._fields['type']._description_selection(self.env))
        for kind, limit in MAX_PER_TYPE.items():
            if len(buttons.filtered(lambda b, kind=kind: b.type == kind)) > limit:
                raise UserError(self.env._(
                    "Meta takes %(count)s button(s) %(type)s at most.",
                    count=limit, type=labels[kind]))
        replies = [button.type == 'quick_reply' for button in buttons]
        if sum(before != after for before, after in zip(replies, replies[1:], strict=False)) > 1:
            raise UserError(self.env._(
                "Meta wants the quick replies side by side: put them all before, or all after, the other buttons."))
        for button in buttons:
            button._meta_check_one()

    def _meta_check_one(self):
        self.ensure_one()
        label = self._label()
        if self.type == 'other':
            raise UserError(self.env._(
                "The button %(button)s (%(type)s) was made in Meta: change this template there.",
                button=label, type=self.meta_type))
        if self.type not in NO_LABEL:
            if not self.text:
                raise UserError(self.env._("A button has no label."))
            if len(self.text) > MAX_TEXT or EXPRESSION.search(self.text):
                raise UserError(self.env._(
                    "The label %(button)s: %(count)s characters at most, without fields.",
                    button=label, count=MAX_TEXT))
        if self.key and len(self.key) > MAX_KEY:
            raise UserError(self.env._(
                "The key of the button %(button)s: %(count)s characters at most.",
                button=label, count=MAX_KEY))
        value = (self.value or '').strip()
        if self.type == 'url':
            self._meta_check_url(label, value)
        elif self.type == 'phone' and (not re.fullmatch(r'\+?[\d\s().-]+', value) or len(value) > MAX_PHONE
                                       or len(re.sub(r'\D', '', value)) < 5):
            raise UserError(self.env._(
                "The number of the button %(button)s: digits with the country code, %(count)s characters at most.",
                button=label, count=MAX_PHONE))
        elif self.type == 'copy_code':
            if not value:
                raise UserError(self.env._("Give the code to copy of the button %(button)s.", button=label))
            if self._expression():
                if not EXPRESSION.fullmatch(value):
                    raise UserError(self.env._("The code to copy is a text, or one field."))
            elif len(value) > MAX_CODE:
                raise UserError(self.env._("A code to copy has %(count)s characters at most.", count=MAX_CODE))

    def _meta_check_url(self, label, value):
        base = self._url_base()
        parts = urlsplit(base)
        if parts.scheme not in ('http', 'https') or not parts.netloc or ' ' in base:
            raise UserError(self.env._("The link of the button %(button)s starts with https://.", button=label))
        if len(base) > MAX_URL:
            raise UserError(self.env._(
                "The link of the button %(button)s: %(count)s characters at most.",
                button=label, count=MAX_URL))
        fields_found = EXPRESSION.findall(value)
        if len(fields_found) > 1 or (fields_found and not value.endswith('}}')):
            raise UserError(self.env._(
                "The link of the button %(button)s takes one field, at its end.",
                button=label))
        if fields_found and not (parts.path or parts.query or parts.fragment):
            raise UserError(self.env._(
                "The link of the button %(button)s needs a / between the address of the site and the field.",
                button=label))

    def _meta_fill_sample(self, record):
        """ A sample of the field, from a document, when none is given. """
        self.ensure_one()
        if self._expression() and not self.sample:
            value = record and self._field_value(record)
            self.sample = (value or 'sample')[:MAX_CODE if self.type == 'copy_code' else None]

    def _meta_definition(self):
        """ The button, as Meta takes it for the review. """
        self.ensure_one()
        definition = {'type': META_TYPES[self.type]}
        if self.type == 'copy_code':
            return {**definition, 'example': (self.sample if self._expression() else self.value.strip())[:MAX_CODE]}
        if self.type == 'request_phone':
            return definition
        definition['text'] = self.text
        if self.type == 'url':
            definition['url'] = self._meta_signature()[2]
            if self._expression():
                definition['example'] = [self.sample]
        elif self.type == 'phone':
            definition['phone_number'] = self.value.strip()
        return definition

    # ------------------------------------------------------------
    # SEND
    # ------------------------------------------------------------

    def _field_value(self, record):
        """ The field of the button for ``record``: for a link, what comes
        after its fixed part, percent-encoded. """
        self.ensure_one()
        value = self.template_id._meta_render_expression(self._expression(), record)
        if self.type != 'url':
            return value
        base = self._url_base()
        # a field may give the whole link, or a path that starts with the / the fixed part ends with
        value = value.removeprefix(base)
        if base.endswith('/'):
            value = value.lstrip('/')
        return quote(value, safe="%/?&=#:;,+@!$'()*~")

    def _meta_component(self, index, record):
        """ What the button needs in a message: the end of a link, the code,
        the key of a quick reply; None when it needs nothing. """
        self.ensure_one()
        component = {'type': 'button', 'index': index}
        if self.type == 'quick_reply' and self.key:
            return {**component, 'sub_type': 'quick_reply', 'parameters': [{'type': 'payload', 'payload': self.key}]}
        expression = self._expression()
        if expression and PLACEHOLDER.match(expression):
            raise UserError(self.env._(
                "The button %(button)s comes from Meta: set its field on the template first.",
                button=self._label()))
        if self.type == 'copy_code':
            code = (self._field_value(record) if expression else self.value or '').strip()
            if not code or len(code) > MAX_CODE:
                raise UserError(self.env._(
                    "The code to copy is empty or longer than %(count)s characters: “%(code)s”.",
                    count=MAX_CODE, code=code))
            return {**component, 'sub_type': 'copy_code', 'parameters': [{'type': 'coupon_code', 'coupon_code': code}]}
        if self.type == 'url' and expression:
            end = self._field_value(record)
            if not end:
                raise UserError(self.env._(
                    "The link of the button %(button)s has nothing to open: its field is empty on this document.",
                    button=self._label()))
            return {**component, 'sub_type': 'url', 'parameters': [{'type': 'text', 'text': end}]}
        return None
