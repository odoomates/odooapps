import json
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, LockError, MissingError, UserError
from odoo.fields import Command
from odoo.tools import format_date, format_datetime, formatLang, html2plaintext, html_sanitize

from odoo.addons.om_ai.models.om_ai_tool import SECRET_FIELD

from .om_ai_tool import SCREEN_ERRORS

NUMBERS = ('integer', 'float', 'monetary')
UNSUPPORTED = ('reference', 'many2one_reference', 'json', 'binary', 'image')
# messages are written with the note tool, or by the user
MESSAGE_MODELS = ('mail.message', 'mail.notification', 'discuss.')
MAX_NOTE = 10000
MAX_SHOWN = 2000
MAX_TEXT = 10000
HIDDEN_HTML = re.compile(r'<(?:img|picture|video|audio|iframe|object|embed|input)\b[^>]*>', re.IGNORECASE)


class OmAiProposal(models.Model):
    """A change the AI proposes: nothing is done until its user applies it. The
    arguments stay on the server, the browser only names the proposal."""
    _name = 'om.ai.proposal'
    _description = 'AI Proposed Change'
    _order = 'id'

    message_id = fields.Many2one('om.ai.conversation.message', required=True, readonly=True, index=True,
                                 ondelete='cascade')
    conversation_id = fields.Many2one(related='message_id.conversation_id')
    user_id = fields.Many2one('res.users', required=True, readonly=True, index=True, ondelete='cascade')
    tool_code = fields.Char(readonly=True, required=True)
    operation = fields.Selection([('write', 'Update'), ('create', 'Create'), ('note', 'Note')], readonly=True,
                                 required=True)
    res_model = fields.Char(readonly=True, required=True)
    arguments = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    # the records as they were when the change was shown
    fingerprint = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    card = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    state = fields.Selection([
        ('waiting', 'Waiting'),
        ('applied', 'Applied'),
        ('discarded', 'Discarded'),
    ], default='waiting', required=True, readonly=True)
    expires_on = fields.Datetime(readonly=True, required=True)
    change_ids = fields.Many2many('om.ai.change', readonly=True)
    done_ids = fields.Char(readonly=True, groups=fields.NO_ACCESS)

    # ------------------------------------------------------------------
    # Making a proposal
    # ------------------------------------------------------------------
    @api.model
    def _methods(self):
        """The tools whose change can be shown in full before it is made."""
        return {
            '_ai_tool_update_records': self._prepare_update,
            '_ai_tool_create_records': self._prepare_create,
            '_ai_tool_post_message': self._prepare_note,
        }

    @api.model
    def _propose(self, answer, tool, arguments):
        """Keep a change for the user; the result is what the AI is told."""
        try:
            with self.env.cr.savepoint():
                values = self._prepare(tool, arguments)
        except SCREEN_ERRORS as error:
            return {'error': str(error.args[0] if error.args else error)}
        hours = max(1, self.env['ir.config_parameter'].sudo().get_int('om_ai_assistant.proposal_hours', 24))
        self.sudo().create(dict(
            self._stored(values), message_id=answer.id, user_id=self.env.uid, tool_code=tool.sudo().code,
            expires_on=fields.Datetime.now() + timedelta(hours=hours)))
        return {'status': 'Shown to the user, who decides. Nothing is saved yet: do not say that it is done, and do '
                          'not propose it again.'}

    @api.model
    def _stored(self, values):
        return {
            'operation': values['operation'], 'res_model': values['model'],
            'arguments': json.dumps(values['arguments'], default=str),
            'fingerprint': json.dumps(values['fingerprint'], default=str, sort_keys=True),
            'card': json.dumps(values['card'], default=str),
        }

    @api.model
    def _prepare(self, tool, arguments):
        """Check a change as the user and work out what to show. Nothing is
        written or tried: only Apply does."""
        arguments = arguments if isinstance(arguments, dict) else {}
        problem = tool._ai_argument_problem(arguments)
        if not problem and str(arguments.get('model')).strip().startswith(MESSAGE_MODELS):
            problem = self.env._('Messages are not records to create or change: add an internal note instead.')
        if problem:
            raise ValueError(problem)
        prepare = self._methods()[tool.sudo().method]
        return prepare(tool, **arguments)

    @api.model
    def _prepare_update(self, tool, model, record_ids, values):
        Model = tool._ai_get_model(tool, model, 'write')
        record_ids = record_ids if isinstance(record_ids, list) else [record_ids]
        if not record_ids or not all(str(res_id).isdigit() for res_id in record_ids):
            raise ValueError(self.env._('Give the ids of the records to change: search for them first.'))
        records = tool._ai_browse(Model, record_ids, 'write')
        values = self._checked_values(tool, Model, values)
        rows = []
        changed = False
        for record in records:
            lines = []
            for name, value in values.items():
                field = Model._fields[name]
                same = field.type != 'one2many' and self._raw(record, field) == self._comparable(field, value)
                changed = changed or not same
                if same and len(records) == 1:
                    continue
                lines.append({'field': name, 'label': field._description_string(self.env),
                              'old': self._show_old(tool, record, field),
                              'new': self._show_new(tool, field, value, record), 'same': same})
            rows.append({'id': record.id, 'name': tool._ai_display_name(record), 'lines': lines})
        if not changed:
            raise ValueError(self.env._('The record already has these values.'))
        return {
            'operation': 'write', 'model': Model._name,
            'arguments': {'model': Model._name, 'record_ids': records.ids, 'values': values},
            'fingerprint': self._fingerprint(records, values), 'card': rows,
        }

    @api.model
    def _prepare_create(self, tool, model, records=None, values=None):
        Model = tool._ai_get_model(tool, model, 'create')
        records = [values] if records is None and values is not None else records
        records = [records] if isinstance(records, dict) else records
        if not isinstance(records, list) or not records:
            raise ValueError(self.env._('Give the records to create as a list of value objects.'))
        limit = tool._ai_batch_limit()
        if len(records) > limit:
            raise ValueError(self.env._('At most %s records per call.', limit))
        checked = [self._checked_values(tool, Model, item) for item in records]
        rows = []
        for item in checked:
            missing = self._missing_fields(Model, item)
            if missing:
                raise ValueError(self.env._('These required fields have no value: %s', ', '.join(missing)))
            rows.append({'id': False, 'name': '', 'lines': [
                {'field': name, 'label': Model._fields[name]._description_string(self.env), 'old': '',
                 'new': self._show_new(tool, Model._fields[name], value)} for name, value in item.items()]})
        return {'operation': 'create', 'model': Model._name,
                'arguments': {'model': Model._name, 'records': checked}, 'fingerprint': {}, 'card': rows}

    @api.model
    def _prepare_note(self, tool, model, record_id, body, kind='note'):
        if kind != 'note':
            raise ValueError(self.env._('Messages to people outside are not sent from here: write the text in your '
                                        'answer, the user sends it.'))
        Model = tool._ai_get_model(tool, model, 'post')
        if not hasattr(Model, 'message_post'):
            raise ValueError(self.env._('Records of "%s" have no chatter.', model))
        record = tool._ai_browse(Model, [record_id])
        body = str(body or '').strip()[:MAX_NOTE]
        if not body:
            raise ValueError(self.env._('The message is empty.'))
        return {
            'operation': 'note', 'model': Model._name,
            'arguments': {'model': Model._name, 'record_id': record.id, 'body': body, 'kind': 'note'},
            'fingerprint': {},
            'card': [{'id': record.id, 'name': tool._ai_display_name(record), 'lines': [
                {'field': False, 'label': self.env._('Internal note'), 'old': '', 'new': body}]}],
        }

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------
    @api.model
    def _checked_values(self, tool, Model, values, depth=0):
        """The values with names resolved to ids and types checked, so that what
        is applied is exactly what is shown."""
        ready = tool._ai_values(Model, values, depth)
        result = {}
        for name, value in ready.items():
            field = Model._fields[name]
            if field.readonly or field.type in UNSUPPORTED:
                raise ValueError(self.env._(
                    'The field "%s" is not filled in by hand in Odoo: tell the user which button changes it.', name))
            if SECRET_FIELD.search(name):
                raise ValueError(self.env._('The field "%s" may hold a secret: the user fills it in.', name))
            if field.type == 'one2many':
                given = values[name] if isinstance(values[name], list) else [values[name]]
                if depth or not given or not all(isinstance(item, dict) for item in given):
                    raise ValueError(self.env._('Lines can only be added to "%s": give the values of each new line.',
                                                name))
                Comodel = self.env[field.comodel_name]
                if Comodel._name.startswith(MESSAGE_MODELS):
                    raise ValueError(self.env._('Messages are not records to create or change: add an internal note '
                                                'instead.'))
                result[name] = [self._checked_values(tool, Comodel, item, depth + 1) for item in given]
            else:
                result[name] = self._checked_value(field, name, value)
        return result

    @api.model
    def _checked_value(self, field, name, value):
        if field.type == 'many2many':
            return [res_id for command in value or [] for res_id in (command[2] or [])
                    if command[0] == Command.SET]
        if field.type == 'boolean':
            if not isinstance(value, bool):
                raise ValueError(self.env._('Give true or false for "%s".', name))
            return value
        if field.type in NUMBERS:
            if isinstance(value, bool) or value is None:
                raise ValueError(self.env._('Give a number for "%s".', name))
            number = float(value)
            return int(number) if field.type == 'integer' else number
        if value in (False, None, ''):
            return False
        if field.type == 'date':
            return fields.Date.to_string(fields.Date.to_date(value))
        if field.type == 'datetime':
            return fields.Datetime.to_string(fields.Datetime.to_datetime(value))
        if field.type in ('char', 'text', 'html'):
            text = str(value)
            if len(text) > MAX_TEXT:
                raise ValueError(self.env._('The text for "%(field)s" is too long: at most %(size)s characters.',
                                            field=name, size=MAX_TEXT))
            return self._checked_html(field, name, text) if field.type == 'html' else text
        return value

    @api.model
    def _checked_html(self, field, name, text):
        """Only what the card can show as text: nothing hidden is saved with it."""
        if not field.sanitize:
            raise ValueError(self.env._('The field "%s" holds a template: the user edits it.', name))
        return str(html_sanitize(HIDDEN_HTML.sub('', text), sanitize_attributes=True, sanitize_style=True,
                                 strip_classes=True))

    @api.model
    def _missing_fields(self, Model, values):
        """Labels of the required fields that neither the values nor Odoo fill in."""
        names = [name for name, field in Model._fields.items()
                 if field.required and field.store and not field.compute and name not in values and not field.related]
        defaults = Model.default_get(names)
        return ['%s (%s)' % (Model._fields[name]._description_string(self.env), name) for name in names
                if defaults.get(name) in (False, None, '') and Model._fields[name].type not in ('boolean', *NUMBERS)]

    @api.model
    def _comparable(self, field, value):
        return sorted(value) if field.type == 'many2many' else value

    @api.model
    def _raw(self, record, field):
        value = self.env['om.ai.change']._raw_value(record.sudo(), field)
        return False if value in (None, '') else value

    @api.model
    def _fingerprint(self, records, names):
        """What tells that a record changed: when it was last written, and the
        values of the fields to change."""
        journal = self.env['om.ai.change']
        return {str(record.id): {
            'stamp': journal._stamp(record),
            'values': {name: self._raw(record, record._fields[name]) for name in names},
        } for record in records}

    @api.model
    def _show_old(self, tool, record, field):
        """The value now, as the privacy rules let the AI see it."""
        value = tool._ai_format_value(record, field)
        if tool._ai_field_rule(record, field.name):
            return str(value or '')
        if field.type in ('one2many', 'many2many') and isinstance(value, dict):
            more = value['count'] - len(value['first'])
            text = ', '.join(str(name) for name in value['first'])
            return '%s +%s' % (text, more) if more > 0 else text
        return self._show(field, value, record)

    @api.model
    def _show_new(self, tool, field, value, record=None):
        if field.type in ('many2one', 'many2many'):
            linked = self.env[field.comodel_name].browse(value if isinstance(value, list) else [value] if value else [])
            return ', '.join(tool._ai_display_name(item) or '' for item in linked)
        if field.type == 'one2many':
            Comodel = self.env[field.comodel_name]
            return '\n'.join('+ %s' % ', '.join('%s: %s' % (
                Comodel._fields[name]._description_string(self.env),
                self._show_new(tool, Comodel, Comodel._fields[name], item)) for name, item in line.items())
                for line in value)
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, value or '')
        # the new text is shown in full: it is what the user agrees to
        return self._show(field, value, record, size=2 * MAX_TEXT)

    @api.model
    def _show(self, field, value, record=None, size=MAX_SHOWN):
        """A plain value the way the user reads it."""
        if field.type == 'boolean':
            return self.env._('Yes') if value else self.env._('No')
        if field.type in NUMBERS:
            return self._show_number(field, value, record)
        if not value:
            return ''
        if field.type == 'date':
            return format_date(self.env, value)
        if field.type == 'datetime':
            return format_datetime(self.env, value, dt_format='medium')
        text = html2plaintext(value).strip() if field.type == 'html' else str(value)
        return text if len(text) <= size else '%s ...' % text[:size]

    @api.model
    def _show_number(self, field, value, record):
        if field.type == 'integer':
            return str(value or 0)
        if field.type == 'monetary':
            name = field.get_currency_field(record) if record else None
            currency = record.sudo()[name] if name else None
            if currency:
                return formatLang(self.env, value or 0.0, currency_obj=currency)
        digits = field.get_digits(self.env) if field.type == 'float' else None
        return formatLang(self.env, value or 0.0, digits=digits[1] if digits else 2)

    # ------------------------------------------------------------------
    # The user decides
    # ------------------------------------------------------------------
    def _open(self):
        """The proposal of the user, locked, with the environment it was made in."""
        self.ensure_one()
        self.env['om.ai']._ai_check_access()
        if not self.exists() or self.sudo().user_id != self.env.user:
            raise AccessError(self.env._('This change was not proposed to you, or it was deleted.'))
        try:
            self.sudo().lock_for_update()
        except LockError:
            raise UserError(self.env._('This change is being applied.')) from None
        self.invalidate_recordset()
        return self.with_env(self.message_id._user_env())

    def _expired(self):
        return self.state == 'waiting' and self.expires_on < fields.Datetime.now()

    def apply(self):
        """Make the change, once. Nothing is taken from the browser but which proposal."""
        proposal = self._open()
        if proposal.state != 'waiting':
            return self._result(self.env._('This change was already decided.'))
        if proposal._expired():
            return self._result(self.env._('This change is too old: ask again.'))
        try:
            notice, touched = proposal._apply()
        except SCREEN_ERRORS as error:
            return self._result(str(error.args[0] if error.args else error))
        self.invalidate_recordset()
        return self._result(notice, touched)

    def _apply(self):
        """(why it was not done or False, the records touched)."""
        row = self.sudo()
        tool = self.env['om.ai.tool']._get_available(codes=[row.tool_code], read_only=False)
        if not tool or tool.sudo().method not in self._methods():
            raise AccessError(self.env._('You may not use the AI tool %s.', row.tool_code))
        self.env['om.ai']._ai_check_ready()
        values = self._prepare(tool, json.loads(row.arguments))
        stored = self._stored(values)
        if stored['fingerprint'] != row.fingerprint:
            # shown again with the values of now: the user decides again
            row.write({'fingerprint': stored['fingerprint'], 'card': stored['card']})
            return self.env._('The record changed since. Check the values and apply again.'), None
        others = self._same_records()
        Change = self.env['om.ai.change'].sudo()
        last = Change.search([], order='id desc', limit=1).id or 0
        result = self.env['om.ai']._ai_confirm_action({'tool': row.tool_code, 'arguments': values['arguments']})
        if result.get('error'):
            return result['error'], None
        changes = Change.search([('id', '>', last), ('user_id', '=', self.env.uid)])
        done = [item['id'] for item in result.get('updated') or result.get('created') or []] or [
            result.get('record_id')]
        row.write({'state': 'applied', 'change_ids': [Command.set(changes.ids)], 'done_ids': json.dumps(done)})
        others._refresh_fingerprint()
        return False, {'model': row.res_model, 'ids': done}

    def _same_records(self):
        """Other changes waiting in the conversation that are still up to date."""
        waiting = self.sudo().search([
            ('user_id', '=', self.env.uid), ('state', '=', 'waiting'), ('operation', '=', 'write'),
            ('id', '!=', self.id), ('res_model', '=', self.sudo().res_model),
            ('message_id.conversation_id', '=', self.sudo().message_id.conversation_id.id)])
        return waiting.with_env(self.env).filtered(lambda other: other._fingerprint_now() == json.loads(
            other.sudo().fingerprint))

    def _fingerprint_now(self):
        arguments = json.loads(self.sudo().arguments)
        records = self.env[arguments['model']].browse(arguments['record_ids']).exists()
        return json.loads(json.dumps(self._fingerprint(records, arguments['values']), default=str))

    def _refresh_fingerprint(self):
        """A change the user just applied does not make his other cards outdated,
        as long as the values they show are the same."""
        self.env.flush_all()
        for proposal in self:
            old, new = json.loads(proposal.sudo().fingerprint), proposal._fingerprint_now()
            if {key: item['values'] for key, item in old.items()} == {key: item['values'] for key, item in new.items()}:
                proposal.sudo().fingerprint = json.dumps(new, sort_keys=True)

    def discard(self):
        proposal = self._open()
        if proposal.state == 'waiting':
            proposal.sudo().state = 'discarded'
        self.invalidate_recordset()
        return self._result()

    def undo(self):
        """Take an applied change back, by the rules of the journal of AI changes."""
        proposal = self._open()
        changes = proposal.sudo().change_ids.with_env(proposal.env)
        if proposal.state != 'applied' or not changes:
            return self._result(self.env._('This change cannot be undone.'))
        try:
            with self.env.cr.savepoint():
                changes.action_undo()
        except (UserError, AccessError, MissingError) as error:
            return self._result(str(error.args[0] if error.args else error))
        row = proposal.sudo()
        touched = {'model': row.res_model, 'ids': json.loads(row.done_ids or '[]'),
                   'gone': row.operation == 'create'}
        self.invalidate_recordset()
        return self._result(touched=touched)

    # ------------------------------------------------------------------
    # The card
    # ------------------------------------------------------------------
    def _result(self, notice=False, touched=None):
        return {'proposal': self._panel_data(), 'notice': notice, 'touched': touched or False}

    def _undone(self):
        changes = self.sudo().change_ids
        return bool(changes) and all(change.state == 'undone' for change in changes)

    def _panel_state(self):
        if self.state == 'applied' and self._undone():
            return 'undone'
        return 'expired' if self._expired() else self.state

    def _panel_data(self):
        """The card for the browser, without what its user may no longer read or
        a newer privacy rule hides."""
        self.ensure_one()
        row = self.sudo()
        state = self._panel_state()
        rows = json.loads(row.card or '[]')
        done = json.loads(row.done_ids or '[]')
        if row.operation == 'create':
            for item, res_id in zip(rows, done, strict=False):
                item['id'] = res_id if state == 'applied' else False
        names = self.message_id._record_names((row.res_model, item['id']) for item in rows if item['id'])
        Tool = self.env['om.ai.tool']
        for item in rows:
            name = names.get((row.res_model, item['id']))
            item['open'] = bool(name)
            if item['id'] and not name:
                item.update(name='#%s' % item['id'], lines=[], closed=True)
                continue
            item['name'] = name or item['name']
            if row.res_model in self.env:
                item['lines'] = [line for line in item['lines'] if not line['field'] or Tool._ai_field_rule(
                    self.env[row.res_model], line['field']) != 'hidden']
        problems = [change.undo_problem for change in row.change_ids if change.undo_problem]
        return {
            'id': self.id, 'operation': row.operation, 'state': state, 'model': row.res_model,
            'model_label': Tool._ai_model_label(row.res_model), 'rows': rows,
            'can_undo': state == 'applied' and bool(row.change_ids) and not problems,
            'undo_problem': problems[0] if problems and state == 'applied' else False,
        }

    def _history_text(self):
        """What the AI is told later in the conversation."""
        row = self.sudo()
        names = self.message_id._record_names(
            (row.res_model, item['id']) for item in json.loads(row.card or '[]') if item['id'])
        operation = {'write': 'update', 'create': 'create', 'note': 'internal note'}[row.operation]
        return '(proposed: %s, %s %s: %s)' % (
            operation, row.res_model, ', '.join('id %s' % res_id for _model, res_id in names) or '-',
            self._panel_state())
