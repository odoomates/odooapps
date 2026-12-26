import re
from contextlib import contextmanager
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.om_whatsapp.tools import MetaApiError

# {{ object.partner_id.name }} in the body of Odoo; {{1}} in the one of Meta
EXPRESSION = re.compile(r'\{\{\s*(.+?)\s*\}\}')
META_VARIABLE = re.compile(r'\{\{\s*(\d+)\s*\}\}')
META_STATES = [
    ('draft', 'Not Submitted'),
    ('PENDING', 'In Review'),
    ('APPROVED', 'Approved'),
    ('REJECTED', 'Rejected'),
    ('PAUSED', 'Paused'),
    ('DISABLED', 'Disabled'),
]
# the picture or the video at the top of a template, as Meta names it, and what
# it takes: the types of file and the most bytes
HEADER_TYPES = {'IMAGE': 'image', 'VIDEO': 'video'}
HEADER_FILES = {
    'image': ({'image/jpeg', 'image/png'}, 5 * 1024 * 1024),
    'video': ({'video/mp4', 'video/3gpp'}, 16 * 1024 * 1024),
}
# Meta keeps a file 30 days
MEDIA_KEPT = timedelta(days=25)
# changing these makes a submitted template one to submit again
META_FIELDS = {'body', 'report_id', 'meta_name', 'meta_category', 'meta_language', 'meta_footer', 'button_ids',
               'meta_header_type'}
# the icon of each button in the preview
BUTTON_ICONS = {'quick_reply': 'reply', 'url': 'open_in_new', 'phone': 'phone', 'copy_code': 'content_copy',
                'request_phone': 'phone'}
# WhatsApp shows three buttons; with more, two and See all options
PREVIEW_BUTTONS = 3


class OmWhatsappTemplate(models.Model):
    """ The templates of a Meta account are approved by Meta before they go
    out: they are the one way to write to a number that has not written in
    the last 24 hours. The body keeps its {{ object... }} fields; Meta gets
    them as {{1}}, {{2}}... with sample values, and the report as a PDF
    header. """
    _inherit = 'om.whatsapp.template'

    meta_name = fields.Char('Name in Meta', compute='_compute_meta_name', store=True, readonly=False, copy=False,
                            help="Lowercase letters, digits and underscores; unique with the language.")
    meta_category = fields.Selection([
        ('UTILITY', 'Utility'),
        ('MARKETING', 'Marketing'),
        ('AUTHENTICATION', 'Authentication'),
    ], string='Category', default='UTILITY',
        help="Utility: about an order, an invoice, an appointment of the customer. Marketing: offers, news. Meta may "
             "change the category it finds wrong.")
    meta_language = fields.Char('Language Code', default='en_US',
                                help="The language of the text, as Meta names it: en_US, en, fr, es, ar, ml...")
    meta_header_type = fields.Selection(
        [('image', 'Picture'), ('video', 'Video')], string='Header',
        help="A picture or a video at the top of the message. A template with a report has its PDF there.")
    meta_header_file = fields.Binary(
        'Header File', attachment=True, copy=True,
        help="Picture: JPEG or PNG, 5 MB at most. Video: MP4 (H.264, AAC), 16 MB at most. Another file of the same "
             "kind goes without a new approval.")
    meta_header_filename = fields.Char('Header File Name')
    # the file at Meta, sent again without uploading it each time
    meta_header_media_id = fields.Char(readonly=True, copy=False)
    meta_header_media_date = fields.Datetime(readonly=True, copy=False)
    meta_header_media_phone = fields.Char(readonly=True, copy=False)
    meta_footer = fields.Char('Footer', help="A short grey line under the text, without fields.")
    meta_status = fields.Selection(META_STATES, string='Meta Status', default='draft', readonly=True, copy=False)
    meta_reason = fields.Char('Reason of Meta', readonly=True, copy=False)
    meta_template_id = fields.Char('Meta Template ID', readonly=True, copy=False, index='btree_not_null')
    meta_waba_id = fields.Char('Business Account ID', readonly=True, copy=False)
    meta_body = fields.Text('Text for Meta', compute='_compute_meta_body')
    variable_ids = fields.One2many('om.whatsapp.template.variable', 'template_id', string='Variables', copy=True)
    button_ids = fields.One2many('om.whatsapp.template.button', 'template_id', string='Buttons', copy=True)
    is_meta = fields.Boolean(compute='_compute_is_meta')

    @api.depends('name')
    def _compute_meta_name(self):
        for template in self.filtered(lambda t: not t.meta_name):
            template.meta_name = re.sub(r'[^a-z0-9]+', '_', (template.name or '').lower()).strip('_')[:512] or False

    @api.depends('account_id.provider')
    def _compute_is_meta(self):
        for template in self:
            template.is_meta = template.account_id.provider == 'meta'

    @api.depends('body')
    def _compute_meta_body(self):
        for template in self:
            template.meta_body = template._meta_text()[0] if template.body else False

    @api.depends('body', 'report_id', 'model', 'account_id.provider', 'meta_footer', 'meta_header_type',
                 'variable_ids.expression', 'variable_ids.sample', 'button_ids.type', 'button_ids.text',
                 'button_ids.value', 'button_ids.sequence', 'button_ids.meta_type')
    def _compute_preview(self):
        super()._compute_preview()

    def _om_whatsapp_preview_values(self, expressions):
        """ For Meta, the samples given for its review first. """
        if not self.is_meta:
            return super()._om_whatsapp_preview_values(expressions)
        samples = {variable.expression: variable.sample for variable in self.variable_ids if variable.sample}
        return {**super()._om_whatsapp_preview_values([e for e in expressions if e not in samples]), **samples}

    def _om_whatsapp_preview_header(self):
        if not self.is_meta or self.report_id or not self.meta_header_type:
            return super()._om_whatsapp_preview_header()
        saved = self._origin
        if self.meta_header_type == 'image' and saved.meta_header_filename:
            source = f'/web/image/{saved._name}/{saved.id}/meta_header_file?unique={saved.write_date.timestamp()}'
            return Markup('<img class="o_om_whatsapp_preview_picture" alt="" src="%s"/>') % source
        return Markup(
            '<div class="o_om_whatsapp_preview_document"><i class="oi" data-icon="%s"></i><span>%s</span></div>') % (
                'videocam' if self.meta_header_type == 'video' else 'image',
                self.meta_header_filename or self.env._("Header"))

    def _om_whatsapp_preview_footer(self):
        if self.is_meta and self.meta_footer:
            return Markup('<div class="o_om_whatsapp_preview_footer">%s</div>') % self.meta_footer
        return super()._om_whatsapp_preview_footer()

    def _om_whatsapp_preview_buttons(self):
        """ The buttons under the text, as WhatsApp shows them. """
        if not self.is_meta or not self.button_ids:
            return super()._om_whatsapp_preview_buttons()
        buttons = self.button_ids.sorted('sequence')
        shown = buttons if len(buttons) <= PREVIEW_BUTTONS else buttons[:PREVIEW_BUTTONS - 1]
        rows = [(BUTTON_ICONS.get(button.type, 'smart_button'), button._label() or '…') for button in shown]
        if len(shown) < len(buttons):
            rows.append(('menu', self.env._("See all options")))
        return Markup('<div class="o_om_whatsapp_preview_buttons">%s</div>') % Markup().join(
            Markup('<div class="o_om_whatsapp_preview_button"><i class="oi me-1" data-icon="%s"></i>%s</div>') % row
            for row in rows)

    def write(self, vals):
        """ A change of what Meta sees makes a template, approved or in
        review, one to submit again; a change of the fields of Odoo behind {{1}}, {{2}}...
        does not. """
        if 'meta_header_file' in vals:
            vals = {**vals, 'meta_header_media_id': False}
        if not (META_FIELDS & set(vals)) or self.env.context.get('om_whatsapp_meta_sync'):
            return super().write(vals)
        with self._meta_watch_changes():
            return super().write(vals)

    @contextmanager
    def _meta_watch_changes(self):
        if self.env.context.get('om_whatsapp_meta_sync'):
            yield
            return
        before = {template: template._meta_signature() for template in self}
        yield
        changed = self.filtered(lambda t: t.meta_status != 'draft' and t._meta_signature() != before[t])
        changed.with_context(om_whatsapp_meta_sync=True).write(
            {'meta_status': 'draft', 'meta_reason': _("Changed: submit it again.")})

    def _meta_signature(self):
        self.ensure_one()
        return (self._meta_text()[0], self._meta_header_format(), self.meta_name, self.meta_category,
                self.meta_language, self.meta_footer, self._meta_button_signature())

    def _meta_header_format(self):
        """ What is at the top of the message, as Meta names it. """
        self.ensure_one()
        if self.report_id:
            return 'DOCUMENT'
        return next((name for name, kind in HEADER_TYPES.items() if kind == self.meta_header_type), False)

    def _meta_button_signature(self):
        self.ensure_one()
        return [button._meta_signature() for button in self.button_ids.sorted(lambda b: (b.sequence, b.id))]

    # ------------------------------------------------------------
    # THE TEXT OF META
    # ------------------------------------------------------------

    def _meta_text(self):
        """ The body as Meta wants it, and the expressions of its {{1}},
        {{2}}...: one number for each different field. """
        self.ensure_one()
        expressions = []

        def number(match):
            expression = match.group(1)
            if expression not in expressions:
                expressions.append(expression)
            return '{{%d}}' % (expressions.index(expression) + 1)

        return EXPRESSION.sub(number, self.body or ''), expressions

    def _meta_sync_variables(self):
        """ One variable for each field of the body, keeping their samples. """
        self.ensure_one()
        _text, expressions = self._meta_text()
        samples = {variable.expression: variable.sample for variable in self.variable_ids}
        record = self.env[self.model].search([], limit=1) if self.model in self.env else None
        commands = [fields.Command.clear()]
        for index, expression in enumerate(expressions, start=1):
            sample = samples.get(expression)
            if not sample and record:
                sample = self._meta_render_expression(expression, record)
            commands.append(fields.Command.create({
                'sequence': index, 'expression': expression, 'sample': sample or _("Sample %(index)s", index=index),
            }))
        self.variable_ids = commands

    def _meta_render_expression(self, expression, record):
        rendered = self._render_template('{{ %s }}' % expression, record._name, record.ids, engine='inline_template')
        return (rendered.get(record.id) or '').strip()

    def _meta_parameters(self, record):
        """ The values of {{1}}, {{2}}... for ``record``, from the fields of
        the body. Meta refuses empty ones: a dash stands for an empty field. """
        self.ensure_one()
        return [self._meta_render_expression(expression, record) or '-' for expression in self._meta_text()[1]]

    def _meta_button_components(self, record):
        """ What the buttons need in a message about ``record``. """
        self.ensure_one()
        components = [button._meta_component(index, record)
                      for index, button in enumerate(self.button_ids.sorted(lambda b: (b.sequence, b.id)))]
        return [component for component in components if component]

    def _meta_check(self):
        self.ensure_one()
        text, expressions = self._meta_text()
        if not self.meta_name or not re.fullmatch(r'[a-z0-9_]+', self.meta_name):
            raise UserError(_("The name in Meta has lowercase letters, digits and underscores only."))
        stripped = text.strip()
        if re.match(r'\{\{\d+\}\}', stripped) or re.search(r'\{\{\d+\}\}$', stripped):
            raise UserError(_("Meta refuses a text that starts or ends with a field: add a word before or after it."))
        if len(text) > 1024:
            raise UserError(_("Meta takes 1024 characters at most in the text of a template."))
        if self.meta_footer and EXPRESSION.search(self.meta_footer):
            raise UserError(_("The footer cannot have fields."))
        if self.meta_header_type and not self.report_id:
            self._meta_check_header()
        self.button_ids._meta_check()
        return text, expressions

    def _meta_check_header(self):
        """ Refuse a file Meta refuses. Return (name, content, mimetype). """
        self.ensure_one()
        content = self.sudo().with_context(bin_size=False).meta_header_file
        if not content:
            raise UserError(self.env._(
                "Set the picture or the video of the header of %(template)s.", template=self.name))
        if self.meta_category == 'AUTHENTICATION':
            raise UserError(self.env._("Meta takes no picture nor video in an authentication template."))
        content = content.content
        mimetype = guess_mimetype(content)
        types, size = HEADER_FILES[self.meta_header_type]
        if mimetype not in types:
            file = self.meta_header_filename or mimetype
            if self.meta_header_type == 'image':
                raise UserError(self.env._("The picture of the header is a JPEG or a PNG: %(file)s is not.", file=file))
            raise UserError(self.env._("The video of the header is an MP4 or a 3GP: %(file)s is not.", file=file))
        if len(content) > size:
            raise UserError(self.env._(
                "The file of the header is too big: %(size)s MB at most.", size=size // (1024 * 1024)))
        return self.meta_header_filename or 'header', content, mimetype

    def _meta_header_media(self, api, phone_number_id):
        """ The id at Meta of the file of the header, for the messages of
        ``phone_number_id``: uploaded once, and again before Meta drops it. """
        self.ensure_one()
        template = self.sudo()
        if template.meta_header_media_id and template.meta_header_media_phone == phone_number_id \
                and template.meta_header_media_date > fields.Datetime.now() - MEDIA_KEPT:
            return template.meta_header_media_id
        media_id = api.upload_media(phone_number_id, *template._meta_check_header())
        template.with_context(om_whatsapp_meta_sync=True).write({
            'meta_header_media_id': media_id,
            'meta_header_media_date': fields.Datetime.now(),
            'meta_header_media_phone': phone_number_id,
        })
        # refused by the database, it is before the message goes
        template.flush_recordset()
        return media_id

    # ------------------------------------------------------------
    # SUBMIT AND SYNC
    # ------------------------------------------------------------

    def _meta_account(self):
        self.ensure_one()
        if self.account_id.provider != 'meta' or not self.account_id.meta_waba_id:
            raise UserError(_("Set a Meta account, connected, on the template: its templates are approved in its "
                              "WhatsApp business account."))
        return self.account_id

    def action_meta_submit(self):
        """ Submit the template to Meta for approval, or its changes. """
        self.check_access('write')
        for template in self:
            account = template._meta_account()
            text, _expressions = template._meta_check()
            template._meta_sync_variables()
            api = account._meta_api()
            components = []
            if template.report_id:
                components.append({
                    'type': 'HEADER', 'format': 'DOCUMENT',
                    'example': {'header_handle': [template._meta_sample_handle(api)]},
                })
            elif template.meta_header_type:
                components.append({
                    'type': 'HEADER', 'format': template._meta_header_format(),
                    'example': {'header_handle': [api.upload_sample(*template._meta_check_header())]},
                })
            body = {'type': 'BODY', 'text': text}
            if template.variable_ids:
                body['example'] = {'body_text': [template.variable_ids.sorted('sequence').mapped('sample')]}
            components.append(body)
            if template.meta_footer:
                components.append({'type': 'FOOTER', 'text': template.meta_footer})
            if buttons := template.button_ids.sorted(lambda b: (b.sequence, b.id)):
                record = self.env[template.model].search([], limit=1) if template.model in self.env else None
                for button in buttons:
                    button._meta_fill_sample(record)
                components.append({'type': 'BUTTONS', 'buttons': [button._meta_definition() for button in buttons]})
            payload = {'name': template.meta_name, 'language': template.meta_language, 'category': template.meta_category,
                       'components': components}
            try:
                if template.meta_template_id and template.meta_waba_id == account.meta_waba_id:
                    answer = api.edit_template(template.meta_template_id, {'category': template.meta_category,
                                                                           'components': components})
                else:
                    answer = api.create_template(account.meta_waba_id, payload)
            except MetaApiError as error:
                raise UserError(_("Meta refused %(template)s: %(error)s", template=template.name, error=error)) from error
            template.with_context(om_whatsapp_meta_sync=True).write({
                'meta_template_id': answer.get('id') or template.meta_template_id,
                'meta_waba_id': account.meta_waba_id,
                'meta_status': answer.get('status') if answer.get('status') in dict(META_STATES) else 'PENDING',
                'meta_category': answer.get('category') or template.meta_category,
                'meta_reason': False,
            })
        return True

    def _meta_sample_handle(self, api):
        """ A PDF of the report for a record, uploaded for the review. """
        self.ensure_one()
        record = self.env[self.model].search([], limit=1)
        report = self._om_whatsapp_render_report(record.id) if record else None
        name, content = report or ('sample.pdf', b'%PDF-1.4\n%%EOF\n')
        return api.upload_sample(name, content, 'application/pdf')

    @api.model
    def _meta_button_values(self, buttons):
        """ The buttons of a template made in Meta, as the ones of Odoo: their
        fields are to choose, as the ones of the text. """
        values = []
        for sequence, data in enumerate(buttons, start=1):
            kind = data.get('type')
            example = data.get('example')
            example = (example[0] if example else False) if isinstance(example, list) else example
            button = {'sequence': sequence, 'text': data.get('text') or False, 'meta_type': kind}
            if kind == 'QUICK_REPLY':
                button['type'] = 'quick_reply'
            elif kind == 'URL':
                url = data.get('url') or ''
                button.update(type='url', value=META_VARIABLE.sub(lambda match: "{{ '%s' }}" % match.group(1), url))
                if META_VARIABLE.search(url):
                    button['sample'] = (example or '').removeprefix(META_VARIABLE.sub('', url)) or False
            elif kind == 'PHONE_NUMBER':
                button.update(type='phone', value=data.get('phone_number'))
            elif kind == 'REQUEST_CONTACT_INFO':
                button['type'] = 'request_phone'
            elif kind == 'COPY_CODE':
                button.update(type='copy_code', value="{{ '1' }}", sample=example)
            else:
                button['type'] = 'other'
            values.append(button)
        return values

    def _meta_is_reviewed(self, data):
        """ Whether Meta, with ``data``, has the template as it is in Odoo:
        changed and not submitted again, what Meta approved is another one. """
        self.ensure_one()
        components = {component.get('type'): component for component in data.get('components') or []}
        text = META_VARIABLE.sub(r'{{\1}}', (components.get('BODY') or {}).get('text') or '')
        buttons = (components.get('BUTTONS') or {}).get('buttons') or []
        Button = self.env['om.whatsapp.template.button']
        footer = (components.get('FOOTER') or {}).get('text') or ''
        return (
            (self._meta_text()[0].strip(), (self.meta_footer or '').strip()) == (text.strip(), footer.strip())
            and self._meta_header_format() == self._meta_known_format((components.get('HEADER') or {}).get('format'))
            and (self.meta_name, self.meta_language, self.meta_category)
            == (data.get('name'), data.get('language'), data.get('category'))
            and self._meta_button_signature() == [Button._meta_signature_of(button) for button in buttons])

    @api.model
    def _meta_known_format(self, header_format):
        """ A header Odoo does not make (a text, a place) counts as none. """
        return header_format if header_format == 'DOCUMENT' or header_format in HEADER_TYPES else False

    def action_meta_sync(self):
        """ The status of the templates in Meta, now. """
        self.check_access('write')
        for account in self.account_id.filtered(lambda a: a.provider == 'meta' and a.meta_waba_id):
            account._meta_sync_templates()
        return True

    def _meta_ready(self, account):
        """ Whether Meta sends this template from ``account``. """
        self.ensure_one()
        return self.meta_status == 'APPROVED' and bool(self.meta_template_id) and self.meta_waba_id == account.meta_waba_id


class OmWhatsappTemplateVariable(models.Model):
    _name = 'om.whatsapp.template.variable'
    _description = 'WhatsApp Template Variable'
    _order = 'sequence, id'

    template_id = fields.Many2one('om.whatsapp.template', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer('Number', help="It is {{1}}, {{2}}... in the text of Meta.")
    expression = fields.Char('Field', required=True, help="What the body has between {{ }}, e.g. object.partner_id.name.")
    sample = fields.Char('Sample', help="An example value, for the review of Meta.")
