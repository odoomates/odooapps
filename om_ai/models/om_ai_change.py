import json
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from .om_ai_privacy_rule import mask_value
from .om_ai_tool import SECRET_FIELD

SKIPPED_TYPES = ('binary', 'image', 'json', 'properties', 'properties_definition')
X2MANY = ('one2many', 'many2many')
SYSTEM_FIELDS = ('id', 'display_name', 'create_uid', 'create_date', 'write_uid', 'write_date')
MAX_NAMES = 10


class OmAiChange(models.Model):
    """A record an AI app created, changed or deleted, with the values before
    and after. A change can be undone as long as nobody touched the record
    since."""
    _name = 'om.ai.change'
    _description = 'AI Change'
    _order = 'id desc'
    _rec_name = 'res_name'

    create_date = fields.Datetime(string='Date', readonly=True, index=True)
    user_id = fields.Many2one('res.users', required=True, readonly=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', readonly=True, ondelete='set null')
    lang = fields.Char(readonly=True)
    app = fields.Char(string='Made By App', readonly=True)
    tool_code = fields.Char(string='Tool', readonly=True)
    model = fields.Char(readonly=True, required=True, index=True)
    res_id = fields.Many2oneReference(string='Record ID', model_field='model', readonly=True)
    res_name = fields.Char(string='Record', readonly=True)
    operation = fields.Selection([('create', 'Created'), ('write', 'Changed'), ('unlink', 'Deleted')],
                                 readonly=True, required=True)
    # raw values: shown through `changes`, which leaves out what the reader may not see
    old_values = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    new_values = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    changes = fields.Html(compute='_compute_changes', sanitize=False)
    state = fields.Selection([('done', 'Done'), ('undone', 'Undone')], default='done', required=True, readonly=True)
    undo_problem = fields.Char(string='Cannot Be Undone', readonly=True)
    undone_by = fields.Many2one('res.users', readonly=True, ondelete='set null')
    undone_on = fields.Datetime(readonly=True)

    # ------------------------------------------------------------------
    # Writing the journal
    # ------------------------------------------------------------------
    @api.model
    def _app_name(self):
        """Who made the change: the AI of Odoo, unless a module says more."""
        return self.env._('Tool Test') if self.env.context.get('om_ai_test') else self.env._('AI in Odoo')

    @api.model
    def _remove_old(self):
        days = self.env['ir.config_parameter'].sudo().get_int('om_ai.change_keep_days', 90)
        if days > 0:
            self.sudo().search([('create_date', '<', fields.Datetime.now() - timedelta(days=days))],
                               limit=10000).unlink()

    @api.model
    def _prepare_change(self, tool, record, operation):
        return {
            'user_id': self.env.uid,
            'company_id': self.env.company.id,
            'lang': self.env.lang or False,
            'app': self._app_name(),
            'tool_code': tool.sudo().code,
            'model': record._name,
            'res_id': record.id,
            'res_name': record.sudo().display_name,
            'operation': operation,
        }

    @api.model
    def _raw_value(self, record, field):
        value = record[field.name]
        if field.type == 'many2one':
            return value.id
        if field.type in X2MANY:
            return sorted(value.ids)
        if isinstance(value, models.BaseModel):
            return '%s,%s' % (value._name, value.id) if value else False
        if field.type in ('date', 'datetime'):
            return field.to_string(value)
        if isinstance(value, str):
            return str(value)
        return value

    @api.model
    def _journal_fields(self, Model, names):
        """The fields to keep: those the AI gave, and the stored fields Odoo
        computes but lets people edit, which may change with them."""
        result = []
        for name, field in Model._fields.items():
            if field.type in SKIPPED_TYPES or name in SYSTEM_FIELDS or SECRET_FIELD.search(name):
                continue
            editable = field.store and field.compute and not field.readonly and field.type not in X2MANY
            if name in names or editable:
                result.append(field)
        return result

    @api.model
    def _snapshot(self, records, names):
        """{record id: {field: value}} as saved in the database."""
        self.env.flush_all()
        records = records.sudo().with_context(active_test=False)
        records.invalidate_recordset()
        kept = self._journal_fields(records, names)
        return {record.id: {field.name: self._raw_value(record, field) for field in kept} for record in records}

    @api.model
    def _stamp(self, record):
        return fields.Datetime.to_datetime(record.sudo().write_date).isoformat() \
            if 'write_date' in record._fields and record.sudo().write_date else False

    @api.model
    def _log_create(self, tool, records, names):
        snapshot = self._snapshot(records, names)
        self.sudo().create([dict(
            self._prepare_change(tool, record, 'create'),
            new_values=json.dumps({
                'values': {name: value for name, value in snapshot[record.id].items() if name in names},
                'stamp': self._stamp(record),
            }, default=str),
            undo_problem=False if self._stamp(record) else self.env._('Odoo does not keep when it was last changed.'),
        ) for record in records])

    @api.model
    def _log_update(self, tool, records, values, before):
        after = self._snapshot(records, values)
        problem = self._update_problem(records, values)
        rows = []
        for record in records:
            old, new = before[record.id], after[record.id]
            changed = [name for name in new if old.get(name) != new[name]]
            if not changed and not problem:
                continue
            lines = {}
            removed = False
            for name in changed:
                field = record._fields[name]
                if field.type == 'one2many':
                    removed = removed or bool(set(old[name]) - set(new[name]))
                    added = self.env[field.comodel_name].browse(sorted(set(new[name]) - set(old[name])))
                    lines[name] = {str(line.id): self._stamp(line) for line in added}
            rows.append(dict(
                self._prepare_change(tool, record, 'write'),
                old_values=json.dumps({'values': {name: old[name] for name in changed}}, default=str),
                new_values=json.dumps({'values': {name: new[name] for name in changed}, 'lines': lines}, default=str),
                undo_problem=problem or (self.env._('Lines were removed.') if removed else False),
            ))
        self.sudo().create(rows)

    @api.model
    def _update_problem(self, records, values):
        """Why a change could not be taken back exactly, or False."""
        for name, value in values.items():
            field = records._fields.get(name)
            if field is None:
                continue
            if SECRET_FIELD.search(name):
                return self.env._('The old value of %s is not kept because it may be a secret.', name)
            if field.type == 'one2many' and any(not isinstance(item, dict)
                                                for item in (value if isinstance(value, list) else [value])):
                return self.env._('Lines were moved or removed.')
        return False

    @api.model
    def _prepare_delete(self, tool, records):
        """The rows of records about to be deleted: their values stay readable,
        but a deleted record cannot come back as it was."""
        names = {name for name, field in records._fields.items() if field.store and field.type not in X2MANY}
        snapshot = self._snapshot(records, names)
        return [dict(
            self._prepare_change(tool, record, 'unlink'),
            old_values=json.dumps({'values': {
                name: value for name, value in snapshot[record.id].items() if value not in (False, None, '')}},
                default=str),
            undo_problem=self.env._('A deleted record cannot be restored: its values are listed here.'),
        ) for record in records]

    # ------------------------------------------------------------------
    # Reading the journal
    # ------------------------------------------------------------------
    @staticmethod
    def _load(text):
        try:
            return json.loads(text or '{}')
        except ValueError:
            return {}

    @api.depends_context('uid', 'lang')
    @api.depends('old_values', 'new_values')
    def _compute_changes(self):
        for change in self:
            change.changes = change._render_changes()

    def _render_changes(self):
        if self.model not in self.env:
            return Markup('<p>%s</p>') % self.env._('The app of this record is no longer installed.')
        Model = self.env[self.model].with_context(active_test=False)
        record = Model.browse(self.res_id).exists()
        if record:
            allowed = record.has_access('read')
        else:
            # the record rules can no longer tell: only who deleted it, or a system administrator
            allowed = Model.has_access('read') and (self.user_id == self.env.user or self.env.is_system())
        if not allowed:
            return Markup('<p>%s</p>') % self.env._('You may not read this record.')
        old = self._load(self.sudo().old_values).get('values') or {}
        new = self._load(self.sudo().new_values).get('values') or {}
        info = Model.fields_get(attributes=['string', 'selection'])
        Tool = self.env['om.ai.tool']
        rows = Markup()
        hidden = 0
        private = 0
        for name in dict.fromkeys([*old, *new]):
            if name not in info:
                hidden += 1
                continue
            field = Model._fields[name]
            rule = Tool._ai_field_rule(Model, name)
            if rule == 'hidden':
                private += 1
                continue
            texts = [self._show(field, info[name], values[name]) if name in values else '' for values in (old, new)]
            if rule:
                texts = [mask_value(field, text) or '' for text in texts]
            rows += Markup('<tr><td>%s</td><td>%s</td><td>%s</td></tr>') % (info[name]['string'], *texts)
        html = Markup('<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th></tr></thead>'
                      '<tbody>%s</tbody></table>') % (
                          self.env._('Field'), self.env._('Before'), self.env._('After'), rows)
        if hidden:
            html += Markup('<p class="text-muted">%s</p>') % self.env._('%s more fields you may not read.', hidden)
        if private:
            html += Markup('<p class="text-muted">%s</p>') % self.env._(
                '%s more fields that a privacy rule keeps away from the AI.', private)
        return html

    def _show(self, field, info, value):
        if field.type == 'boolean':
            return self.env._('Yes') if value else self.env._('No')
        if value in (False, None, '', []):
            return ''
        if field.type in ('many2one', *X2MANY):
            ids = value if isinstance(value, list) else [value]
            records = self.env[field.comodel_name].with_context(active_test=False).browse(ids).exists()
            readable = records._filtered_access('read') if records else records
            names = {record.id: self.env['om.ai.tool']._ai_display_name(record) for record in readable}
            text = ', '.join(names.get(record_id) or '#%s' % record_id for record_id in ids[:MAX_NAMES])
            return '%s ...' % text if len(ids) > MAX_NAMES else text
        if info.get('selection'):
            return dict(info['selection']).get(value, value)
        return str(value)

    # ------------------------------------------------------------------
    # Undo
    # ------------------------------------------------------------------
    def action_undo(self):
        """Take the changes back, the last one first, with the rights of the
        user who asks. When one cannot be undone, none is."""
        self.check_access('read')
        for change in self.sorted('id', reverse=True):
            change._undo()
        return True

    def action_open_record(self):
        self.ensure_one()
        if self.model not in self.env or not self.env[self.model].browse(self.res_id).exists():
            raise UserError(self.env._('%s no longer exists.', self.res_name or self.res_id))
        return {'type': 'ir.actions.act_window', 'res_model': self.model, 'res_id': self.res_id,
                'views': [(False, 'form')], 'target': 'current'}

    def _stop(self, reason):
        raise UserError(self.env._('The change of "%(record)s" cannot be undone: %(reason)s',
                                   record=self.res_name or self.res_id, reason=reason))

    def _undo(self):
        self.ensure_one()
        # two people may ask at the same time
        self.lock_for_update()
        self.invalidate_recordset(['state'])
        if self.state == 'undone':
            self._stop(self.env._('it is already undone.'))
        if self.undo_problem:
            self._stop(self.undo_problem)
        if self.model not in self.env:
            self._stop(self.env._('the app of this record is no longer installed.'))
        user = self.env.user
        company = self.company_id or self.env.company
        if company not in user.company_ids:
            self._stop(self.env._('it was made in a company you do not work in.'))
        companies = (company | user.company_ids).ids
        record = self.env[self.model].with_context(
            lang=self.sudo().lang or self.env.lang, allowed_company_ids=companies, active_test=False,
        ).browse(self.res_id).exists()
        if not record:
            self._stop(self.env._('the record was deleted since.'))
        if self.operation == 'create':
            self._undo_create(record)
        else:
            self._undo_write(record)
        self.sudo().write({'state': 'undone', 'undone_by': self.env.uid, 'undone_on': fields.Datetime.now()})

    def _undo_create(self, record):
        self.env.flush_all()
        record.invalidate_recordset()
        if self._stamp(record) != self._load(self.sudo().new_values).get('stamp'):
            self._stop(self.env._('someone changed the record since.'))
        record.unlink()

    def _undo_write(self, record):
        old = self._load(self.sudo().old_values).get('values') or {}
        data = self._load(self.sudo().new_values)
        new = data.get('values') or {}
        lines = data.get('lines') or {}
        if any(name not in record._fields for name in old):
            self._stop(self.env._('a field no longer exists.'))
        self._check_untouched(record, new, self.env._('someone changed these fields since: %s'))
        vals = {}
        for name, value in old.items():
            field = record._fields[name]
            if field.type == 'one2many':
                added = self.env[field.comodel_name].with_env(record.env).browse(map(int, lines.get(name) or {}))
                if any(self._stamp(line) != lines[name][str(line.id)] for line in added):
                    self._stop(self.env._('someone changed the added lines since.'))
                vals[name] = [Command.delete(line.id) for line in added]
            elif field.type in ('many2one', 'many2many'):
                ids = value if isinstance(value, list) else [value] if value else []
                if len(self.env[field.comodel_name].sudo().browse(ids).exists()) != len(ids):
                    self._stop(self.env._('a linked record was deleted since.'))
                vals[name] = [Command.set(ids)] if field.type == 'many2many' else value
            else:
                vals[name] = value
        record.write(vals)
        self._check_untouched(record, old, self.env._('Odoo does not take back these fields: %s'))

    def _check_untouched(self, record, values, message):
        """Stop when the record does not hold these values."""
        current = self._snapshot(record, values)[record.id]
        different = [name for name, value in values.items() if current.get(name) != value]
        if different:
            self._stop(message % ', '.join(
                record._fields[name]._description_string(self.env) or name for name in different))
