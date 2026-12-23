import base64
import binascii
import copy
import json
import logging
import re

import psycopg2
import pytz
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.fields import Command
from odoo.osv import expression
from odoo.service.model import _as_validation_error

_logger = logging.getLogger(__name__)

BLOCKED_MODEL_PREFIXES = ('ir.', 'base.', 'bus.', 'om.ai.', 'res.users.apikeys', 'res.users.settings',
                          'res.users.log', 'res.device', 'auth.', 'mail.mail', 'iap.', 'payment.provider',
                          'fetchmail.', 'mail.alias')
OPERATORS = ('=', '!=', '>', '>=', '<', '<=', 'in', 'not in', 'ilike', 'not ilike', 'like', 'not like', '=ilike')
SKIPPED_FIELD_TYPES = ('binary', 'json', 'properties', 'properties_definition')
MAX_LIMIT = 50
MAX_GROUPS = 200
AGGREGATE_FUNCTIONS = ('sum', 'avg', 'min', 'max', 'count', 'count_distinct')
TEXT_MIMETYPES = ('application/json', 'application/xml', 'application/javascript', 'application/x-yaml',
                  'application/csv', 'application/sql')
IMAGE_MIMETYPES = ('image/png', 'image/jpeg', 'image/gif', 'image/webp')
MAX_TEXT_CHARS = 100000
MAX_OFFSET = 10000
# fields that may hold a password or a key
SECRET_FIELD = re.compile(r'passw|secret|api_?key|private_?key|access_?key|credential|(^|_)(token|otp|totp)(_|$)'
                          r'|^signup_url$', re.IGNORECASE)
# a trial call sends no mail, notification or invitation
TRIAL_CONTEXT = {
    'om_ai_trial': True,
    'tracking_disable': True,
    'mail_notrack': True,
    'mail_create_nolog': True,
    'mail_create_nosubscribe': True,
    'mail_auto_subscribe_no_notify': True,
    'mail_notify_force_send': False,
    'no_reset_password': True,
}
MAX_FILTER_LEAVES = 50
MAX_FILTER_DEPTH = 4
MAX_PATH_LENGTH = 4
# the built-in tools that take filters, and the schema of their filters
DOMAIN_METHODS = ('_ai_tool_search_records', '_ai_tool_count_records', '_ai_tool_aggregate_records')
CONDITIONS_SCHEMA = {'type': 'array', 'items': {'type': 'object'}}
FILTERS_SCHEMA = {
    'type': 'array',
    'description': 'Conditions combined with AND. A condition is {"field": ..., "operator": ..., "value": ...}; the '
                   'field may be a path such as country_id.name. {"any_of": [[conditions], [conditions]]} matches '
                   'when one of the lists matches (OR); {"not": [conditions]} matches when the list does not.',
    'items': {'type': 'object', 'properties': {
        'field': {'type': 'string'},
        'operator': {'type': 'string', 'enum': list(OPERATORS)},
        'value': {},
        'any_of': {'type': 'array', 'items': CONDITIONS_SCHEMA},
        'not': CONDITIONS_SCHEMA,
    }},
}
OFFSET_SCHEMA = {'type': 'integer', 'description': 'Records to skip, for the next page (at most %s)' % MAX_OFFSET}


class OmAiTool(models.Model):
    """A function the AI may call. The tool runs as the user who talks to the
    AI, with that user's access rights and record rules.

    To add a tool from another module, add a record and a method named
    ``_ai_tool_<something>(self, tool, **arguments)`` on this model that returns
    JSON-serialisable data."""
    _name = 'om.ai.tool'
    _description = 'AI Tool'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, help='Function name given to the AI (letters, digits, underscores).')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(required=True, help='Tells the AI what the tool does and when to use it.')
    parameters_schema = fields.Text(string='Parameters (JSON Schema)', required=True,
                                    default='{"type": "object", "properties": {}}')
    method = fields.Char(required=True, help='Python method of om.ai.tool, starting with _ai_tool_.')
    read_only = fields.Boolean(default=True,
                               help='Read-only tools run directly. Other tools wait for the user to confirm.')
    model_ids = fields.Many2many('ir.model', string='Allowed Models',
                                 help='Models the tool may read. Leave empty for every model the user may read.')
    group_ids = fields.Many2many('res.groups', string='Allowed Groups',
                                 help='Only users of these groups may use the tool. Empty for all AI users.')
    server_action_id = fields.Many2one(
        'ir.actions.server', ondelete='cascade',
        help='Run this server action as the user. The arguments are in the context key ai_arguments, '
             'record_ids become the active records.')

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'The tool code must be unique.'),
    ]

    @api.onchange('server_action_id')
    def _onchange_server_action_id(self):
        for tool in self.filtered('server_action_id'):
            tool.method = '_ai_tool_server_action'
            tool.read_only = False
            if not tool.description:
                tool.description = tool.server_action_id.name

    @api.constrains('code', 'method', 'parameters_schema')
    def _check_definition(self):
        for tool in self:
            if not tool.code.replace('_', '').isalnum():
                raise ValidationError(_('The tool code may only contain letters, digits and underscores.'))
            if not tool.method.startswith('_ai_tool_'):
                raise ValidationError(_('The tool method must start with _ai_tool_.'))
            try:
                schema = json.loads(tool.parameters_schema)
            except ValueError:
                schema = None
            if not isinstance(schema, dict):
                raise ValidationError(_('The parameters must be a JSON Schema object.'))

    # ------------------------------------------------------------------
    # Registry
    # ------------------------------------------------------------------
    @api.model
    def _get_available(self, codes=None, read_only=None):
        domain = [('active', '=', True)]
        if codes:
            domain.append(('code', 'in', list(codes)))
        if read_only is not None:
            domain.append(('read_only', '=', read_only))
        tools = self.sudo().search(domain)
        user = self.env.user
        return tools.filtered(lambda tool: not tool.group_ids or tool.group_ids & user.groups_id).with_env(self.env)

    def _get_parameters(self):
        """JSON schema of the arguments of the tool."""
        self.ensure_one()
        tool = self.sudo()
        schema = json.loads(tool.parameters_schema)
        properties = schema.get('properties')
        if tool.method in DOMAIN_METHODS and isinstance(properties, dict) and 'filters' in properties:
            # groups of alternatives and negations, also on databases that keep an older schema
            properties['filters'] = copy.deepcopy(FILTERS_SCHEMA)
            if tool.method == '_ai_tool_search_records':
                properties.setdefault('offset', dict(OFFSET_SCHEMA))
        if tool.server_action_id.model_id:
            properties = schema.setdefault('properties', {})
            properties.setdefault('record_ids', {
                'type': 'array', 'items': {'type': 'integer'},
                'description': 'Ids of the %s records to run the action on' % tool.server_action_id.model_id.model,
            })
        return schema

    def _to_spec(self):
        """Tool definitions in the normalised format of the engine."""
        return [{
            'name': tool.code,
            'description': tool.description,
            'parameters': tool._get_parameters(),
        } for tool in self.sudo()]

    def _execute(self, arguments):
        """Run the tool as the current user. Errors are returned to the AI as text."""
        self.ensure_one()
        tool = self.sudo()
        if not hasattr(type(self), tool.method) or not tool.method.startswith('_ai_tool_'):
            return {'error': 'Unknown tool method.'}
        try:
            with self.env.cr.savepoint():
                return getattr(self.with_env(self.env), tool.method)(tool, **(arguments or {}))
        except (AccessError, MissingError, UserError, ValidationError, ValueError, TypeError, KeyError) as error:
            return {'error': str(error.args[0] if error.args else error)}
        except psycopg2.IntegrityError as error:
            return {'error': self._ai_integrity_message(error)}

    def _ai_argument_problem(self, arguments):
        """Arguments that are missing or unknown, or None."""
        self.ensure_one()
        schema = self._get_parameters()
        properties = schema.get('properties') or {}
        missing = [key for key in schema.get('required') or [] if key not in arguments]
        unknown = [key for key in arguments if key not in properties] \
            if properties and not self.sudo().server_action_id else []
        return '; '.join(filter(None, [
            missing and 'Missing arguments: %s' % ', '.join(missing),
            unknown and 'Unknown arguments: %s' % ', '.join(unknown),
        ])) or None

    def _ai_trial_problem(self):
        """Hook: why the changes of this tool cannot be undone after a trial, or None."""
        return None

    def _ai_trial(self, arguments):
        """Run the tool and undo it. No mail, notification or invitation is
        sent, and what would run after the commit (sending mails, calling
        webhooks, notifying browsers) is dropped. What the call itself does
        outside the database is not undone. Errors are raised."""
        self.ensure_one()
        tool = self.sudo()
        runner = self.with_context(**TRIAL_CONTEXT)
        postcommit = self.env.cr.postcommit
        callbacks = len(postcommit._funcs)
        data = {key: copy.copy(value) for key, value in postcommit.data.items()}
        try:
            with self.env.cr.savepoint() as savepoint:
                result = getattr(runner, tool.method)(tool, **arguments)
                # constraints and computed values, then nothing is kept
                self.env.flush_all()
                savepoint.close(rollback=True)
            return dict(result, dry_run=True,
                        note=_('Nothing was saved: this is what the call would do.'))
        finally:
            self._ai_drop_callbacks(postcommit, callbacks, data)

    @staticmethod
    def _ai_drop_callbacks(callbacks, count, data):
        """Forget the after-commit work added since the queue held ``count``
        functions and ``data``."""
        while len(callbacks._funcs) > count:
            callbacks._funcs.pop()
        callbacks.data.clear()
        callbacks.data.update(data)

    def _ai_integrity_message(self, error):
        """Readable text of a database constraint error, as Odoo shows it."""
        return _as_validation_error(self.env, error).args[0]

    # ------------------------------------------------------------------
    # Helpers for the built-in tools
    # ------------------------------------------------------------------
    def _ai_get_model(self, tool, model_name, operation='read'):
        """The model to work on, checked for the tool and the user.

        :param operation: read, create, write, unlink, post (chatter) or method (server actions)
        """
        model_name = (model_name or '').strip()
        if model_name not in self.env or model_name.startswith(BLOCKED_MODEL_PREFIXES):
            raise ValueError(_('Unknown or unavailable model "%s". Use find_models first.', model_name))
        Model = self.env[model_name]
        if Model._transient or Model._abstract:
            raise ValueError(_('Model "%s" holds no records.', model_name))
        if tool.model_ids and model_name not in tool.model_ids.mapped('model'):
            raise ValueError(_('This tool may not read "%s".', model_name))
        if not Model.check_access_rights('read', raise_exception=False):
            raise AccessError(_('You are not allowed to read "%s".', model_name))
        self._ai_check_operation(Model, operation)
        if operation in ('create', 'write', 'unlink') \
                and not Model.check_access_rights(operation, raise_exception=False):
            raise AccessError(_('You are not allowed to %(operation)s records of "%(model)s".',
                                operation=operation, model=model_name))
        return Model

    def _ai_check_operation(self, Model, operation):
        """Hook for modules that limit what the tools may do on a model.
        Raise an AccessError to refuse. The access rights of the user always apply."""
        return True

    def _ai_model_allowed(self, model_name, operation='read'):
        """Whether :meth:`_ai_check_operation` lets the tools use the model."""
        try:
            self._ai_check_operation(self.env[model_name], operation)
        except AccessError:
            return False
        return True

    @api.model
    def _ai_batch_limit(self):
        """Most records a tool may create, change or delete in one call."""
        return max(1, self.env['ir.config_parameter'].sudo().get_int('om_ai.tool_batch_limit', 20))

    @api.model
    def _ai_attachment_limit(self):
        """Largest attachment (bytes) a tool may return or upload."""
        return max(1, self.env['ir.config_parameter'].sudo().get_int('om_ai.tool_attachment_kb', 1024)) * 1024

    def _ai_record_ids(self, record_ids):
        if isinstance(record_ids, (int, str)):
            record_ids = [record_ids]
        if not isinstance(record_ids, list) or not record_ids:
            raise ValueError(_('Give the record ids as a list of integers.'))
        ids = list(dict.fromkeys(self._ai_int(record_id) for record_id in record_ids))
        limit = self._ai_batch_limit()
        if len(ids) > limit:
            raise ValueError(_('At most %s records per call.', limit))
        return ids

    def _ai_int(self, value):
        """An id given by the AI: an integer or its digits, never true/false or 1.5."""
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            raise ValueError(_('Ids are whole numbers: %s is not one.', json.dumps(value)))
        return int(value)

    def _ai_browse(self, Model, record_ids, operation='read'):
        ids = self._ai_record_ids(record_ids)
        records = Model.browse(ids).exists()
        missing = set(ids) - set(records.ids)
        if missing:
            raise MissingError(_('Records not found: %s.', ', '.join(map(str, sorted(missing)))))
        records.check_access_rights(operation)
        records.check_access_rule(operation)
        self._ai_check_records(records)
        return records

    def _ai_check_records(self, records):
        """Hook for modules that limit which records of a model the tools may
        reach. Raise an AccessError to refuse. The record rules of the user
        always apply."""
        return True

    def _ai_values(self, Model, values, depth=0):
        """Turn simple values of the AI into ORM values. Relations take ids (or a name
        to look up), one2many lines take a list of value dicts."""
        if not isinstance(values, dict) or not values:
            raise ValueError(_('Give the values as an object of field names and values.'))
        info = Model.fields_get(attributes=['type', 'readonly', 'relation', 'selection'])
        result = {}
        for name, value in values.items():
            field = Model._fields.get(name)
            if name not in info or not field or name in ('id', 'create_uid', 'create_date', 'write_uid',
                                                         'write_date', 'display_name'):
                raise ValueError(_('Unknown field "%(field)s" on %(model)s.', field=name, model=Model._name))
            ftype = info[name]['type']
            if ftype in ('binary', 'properties', 'properties_definition') or \
                    (field.compute and not field.inverse and not field.store) or \
                    (field.compute and not field.store and field.readonly):
                raise ValueError(_('The field "%s" cannot be set by a tool.', name))
            if ftype == 'many2one':
                value = self._ai_relation_id(info[name]['relation'], value)
            elif ftype in ('many2many', 'one2many'):
                value = self._ai_x2many(field, info[name]['relation'], value, depth)
            elif ftype == 'selection' and value not in (False, None):
                keys = {key: key for key, _label in info[name]['selection']}
                keys.update({str(label).lower(): key for key, label in info[name]['selection']})
                if value not in keys and str(value).lower() not in keys:
                    allowed = ', '.join(key for key, _label in info[name]['selection'])
                    raise ValueError(_('"%(value)s" is not a value of %(field)s. Use one of: %(values)s',
                                       value=value, field=name, values=allowed))
                value = keys.get(value) or keys[str(value).lower()]
            result[name] = value
        return result

    def _ai_relation_id(self, relation, value):
        if value in (False, None, 0, ''):
            return False
        if isinstance(value, dict):
            value = value.get('id') or value.get('name')
        if isinstance(value, bool):
            raise ValueError(_('Give an id or a name for a %s.', relation))
        if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
            record = self.env[relation].browse(int(value)).exists()
            if not record:
                raise MissingError(_('No %(model)s with id %(id)s.', model=relation, id=value))
            return record.id
        matches = self.env[relation].name_search(str(value), operator='=ilike', limit=2) or \
            self.env[relation].name_search(str(value), limit=2)
        if not matches:
            raise ValueError(_('No record of %(model)s matches "%(name)s".', model=relation, name=value))
        if len(matches) > 1:
            raise ValueError(_('Several records of %(model)s match "%(name)s": give an id.',
                               model=relation, name=value))
        return matches[0][0]

    def _ai_x2many(self, field, relation, value, depth):
        """Commands of a one2many or many2many field. Lines are records of
        their own model: what a command does to them is checked on that model."""
        Comodel = self.env[relation]
        if value in (False, None):
            if field.type == 'one2many':
                # the lines of a one2many are removed
                self._ai_check_operation(Comodel, 'unlink')
            return [Command.clear()]
        if not isinstance(value, list):
            value = [value]
        commands = []
        for item in value:
            if isinstance(item, dict) and field.type == 'one2many':
                if depth >= 1:
                    raise ValueError(_('Lines inside lines are not supported.'))
                self._ai_check_operation(Comodel, 'create')
                commands.append(Command.create(self._ai_values(Comodel, item, depth + 1)))
            else:
                record_id = self._ai_relation_id(relation, item)
                if record_id:
                    if field.type == 'one2many':
                        # an existing line moves to this record
                        self._ai_check_operation(Comodel, 'write')
                    commands.append(Command.link(record_id))
        if field.type == 'many2many' and all(command[0] == Command.LINK for command in commands):
            return [Command.set([command[1] for command in commands])]
        return commands

    def _ai_fields_info(self, Model):
        """Fields the user may read (fields_get hides the others). Only real
        fields: the group check boxes fields_get adds on users are left out."""
        info = Model.fields_get(attributes=['type', 'string', 'relation', 'selection'])
        return {name: value for name, value in info.items()
                if value['type'] not in SKIPPED_FIELD_TYPES and name in Model._fields}

    def _ai_query_fields_info(self, Model):
        """Fields the tools may filter, sort, group and aggregate on."""
        return self._ai_fields_info(Model)

    def _ai_domain(self, Model, filters):
        """The domain of the filters of the AI: conditions combined with AND,
        groups of alternatives (any_of) and negations (not). Every field of a
        path is checked like the model itself."""
        domain = self._ai_domain_all(Model, filters or [], 0, [0])
        return [] if domain == expression.TRUE_DOMAIN else domain

    def _ai_domain_all(self, Model, filters, depth, counter):
        if isinstance(filters, dict):
            filters = [filters]
        if not isinstance(filters, list):
            raise ValueError(_('Each filter needs field, operator and value.'))
        return expression.AND([self._ai_domain_item(Model, item, depth, counter) for item in filters])

    def _ai_domain_item(self, Model, item, depth, counter):
        if not isinstance(item, dict):
            raise ValueError(_('Each filter needs field, operator and value.'))
        if 'any_of' in item or 'not' in item:
            return self._ai_domain_group(Model, item, depth, counter)
        counter[0] += 1
        if counter[0] > MAX_FILTER_LEAVES:
            raise ValueError(_('At most %s conditions per call.', MAX_FILTER_LEAVES))
        path = str(item.get('field') or '')
        operator = str(item.get('operator') or '=').lower()
        value = item.get('value')
        field = self._ai_check_path(Model, path)
        if operator not in OPERATORS:
            raise ValueError(_('Operator "%s" is not allowed.', operator))
        if operator in ('in', 'not in') and not isinstance(value, list):
            value = [value]
        values = value if isinstance(value, list) else [value]
        if field.relational and any(isinstance(item_value, str) for item_value in values):
            # a name to match: the names of the related model are searched
            self._ai_path_model(field.comodel_name)
        return [(path, operator, value)]

    def _ai_domain_group(self, Model, item, depth, counter):
        if len(item) != 1:
            raise ValueError(_('A group of filters has one key only: any_of or not.'))
        if depth >= MAX_FILTER_DEPTH:
            raise ValueError(_('Groups of filters may be nested %s levels deep at most.', MAX_FILTER_DEPTH))
        if 'not' in item:
            if not item['not']:
                raise ValueError(_('"not" needs a list of conditions.'))
            return ['!'] + self._ai_domain_all(Model, item['not'], depth + 1, counter)
        alternatives = item['any_of']
        if not isinstance(alternatives, list) or not alternatives:
            raise ValueError(_('"any_of" needs a list of alternatives.'))
        return expression.OR([self._ai_domain_all(Model, alternative, depth + 1, counter)
                              for alternative in alternatives])

    def _ai_check_path(self, Model, path):
        """The last field of a path such as partner_id.country_id.code. Every
        field must be one the user may read, every model on the way one the
        tools may read."""
        names = path.split('.')
        if not path or len(names) > MAX_PATH_LENGTH:
            raise ValueError(_('Unknown field "%(field)s" on %(model)s.', field=path, model=Model._name))
        current = Model
        field = None
        for index, name in enumerate(names):
            if index:
                if not field.relational:
                    raise ValueError(_('"%(field)s" of %(model)s is not a relation.', field=field.name,
                                       model=current._name))
                current = self._ai_path_model(field.comodel_name)
            if name not in self._ai_query_fields_info(current):
                raise ValueError(_('Unknown field "%(field)s" on %(model)s.', field=path, model=Model._name))
            field = current._fields[name]
        return field

    def _ai_path_model(self, model_name):
        """A model reached through a relation of a filter, a sort or a group:
        same rules as the model of the tool."""
        if model_name not in self.env or model_name.startswith(BLOCKED_MODEL_PREFIXES):
            raise ValueError(_('Filters may not go through "%s".', model_name))
        Comodel = self.env[model_name]
        if not Comodel.check_access_rights('read', raise_exception=False):
            raise AccessError(_('You are not allowed to read "%s".', model_name))
        self._ai_check_operation(Comodel, 'read')
        return Comodel

    def _ai_check_hop(self, Model, name):
        """Sorting or grouping by a relation uses the related model too."""
        field = Model._fields[name]
        if field.relational:
            self._ai_path_model(field.comodel_name)

    def _ai_pick_fields(self, Model, names):
        info = self._ai_fields_info(Model)
        if names:
            picked = [name for name in names if name in info]
        else:
            preferred = ['name', 'display_name', 'state', 'partner_id', 'email', 'phone', 'country_id', 'date',
                         'date_order', 'invoice_date', 'amount_total', 'list_price', 'qty_available', 'user_id',
                         'company_id', 'stage_id']
            picked = [name for name in preferred if name in info]
        return picked[:25]

    def _ai_text_limit(self):
        """Most characters of a text value the read tools return."""
        return 500

    def _ai_note_truncated(self):
        """Whether the read tools list the text fields they cut."""
        return False

    def _ai_display_name(self, records):
        """Name of records the user may read, as Odoo shows it: computed as
        superuser, so a related record the user may not read does not fail."""
        return records.sudo().display_name or False

    def _ai_format_value(self, record, field):
        """The value of a field for the AI. Raises AccessError when the user may
        not read it."""
        value = record[field.name]
        if field.type == 'many2one':
            # like Odoo's own read: the name of the linked record is shown
            return self._ai_display_name(value)
        if field.type in ('one2many', 'many2many'):
            readable = value._filter_access_rules('read')
            return {'count': len(value), 'first': [self._ai_display_name(item) for item in readable[:5]]}
        if field.type == 'datetime':
            return fields.Datetime.to_string(value)
        if field.type == 'date':
            return fields.Date.to_string(value)
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, value)
        if field.type == 'html' or isinstance(value, str):
            return value or ''
        return value

    def _ai_format(self, records, field_names):
        rows = []
        limit = self._ai_text_limit()
        note = self._ai_note_truncated()
        for record in records:
            row = {'id': record.id, 'display_name': self._ai_display_name(record)}
            truncated = []
            skipped = []
            for name in field_names:
                field = record._fields[name]
                try:
                    value = self._ai_format_value(record, field)
                except AccessError:
                    # e.g. a computed total that reads a model the user may not read
                    skipped.append(name)
                    continue
                if isinstance(value, str) and (field.type == 'html' or field.type in ('char', 'text')):
                    if len(value) > limit:
                        truncated.append(name)
                    value = value[:limit]
                row[name] = value
            if note and truncated:
                row['truncated_fields'] = truncated
            if skipped:
                row['skipped_fields'] = skipped
            rows.append(row)
        return rows

    # ------------------------------------------------------------------
    # Built-in read-only tools
    # ------------------------------------------------------------------
    def _ai_tool_find_models(self, tool, query=''):
        IrModel = self.env['ir.model'].sudo()
        domain = [('transient', '=', False)]
        if query:
            domain += ['|', ('name', 'ilike', query), ('model', 'ilike', query)]
        result = []
        for model in IrModel.search(domain, limit=200, order='model'):
            name = model.model
            if name not in self.env or name.startswith(BLOCKED_MODEL_PREFIXES) or self.env[name]._abstract:
                continue
            if tool.model_ids and model not in tool.model_ids:
                continue
            if self.env[name].check_access_rights('read', raise_exception=False) \
                    and self._ai_model_allowed(name):
                result.append({'model': name, 'name': model.name})
            if len(result) >= 25:
                break
        return {'models': result}

    def _ai_tool_model_fields(self, tool, model):
        Model = self._ai_get_model(tool, model)
        info = self._ai_fields_info(Model)
        fields_list = []
        for name, value in sorted(info.items()):
            entry = {'name': name, 'type': value['type'], 'label': value['string']}
            if value.get('relation'):
                entry['relation'] = value['relation']
            if value.get('selection'):
                entry['values'] = [key for key, _label in value['selection']][:20]
            fields_list.append(entry)
        return {'model': model, 'fields': fields_list[:200]}

    def _ai_tool_search_records(self, tool, model, filters=None, fields=None, limit=10, order=None, offset=0):
        Model = self._ai_get_model(tool, model)
        domain = self._ai_domain(Model, filters)
        limit = max(1, min(int(limit or 10), MAX_LIMIT))
        offset = self._ai_int(offset or 0)
        if not 0 <= offset <= MAX_OFFSET:
            raise ValueError(_('offset must be between 0 and %s: add filters to see further.', MAX_OFFSET))
        if order:
            info = self._ai_query_fields_info(Model)
            name, _sep, direction = str(order).strip().partition(' ')
            stored = Model._fields.get(name)
            if name in info and stored and stored.store:
                self._ai_check_hop(Model, name)
                order = '%s %s' % (name, 'desc' if direction.lower() == 'desc' else 'asc')
            else:
                order = None
        records = Model.search(domain, offset=offset, limit=limit, order=order or None)
        if not offset and len(records) < limit:
            total = len(records)
        else:
            total = Model.search_count(domain)
        result = {'model': model, 'total': total,
                  'records': self._ai_format(records, self._ai_pick_fields(Model, fields))}
        if offset:
            result['offset'] = offset
        if offset + len(records) < total:
            result['next_offset'] = offset + len(records)
        return result

    def _ai_tool_read_record(self, tool, model, record_id, fields=None):
        Model = self._ai_get_model(tool, model)
        record = Model.browse(self._ai_int(record_id)).exists()
        if not record:
            raise MissingError(_('Record %s not found.', record_id))
        record.check_access_rights('read')
        record.check_access_rule('read')
        self._ai_check_records(record)
        return self._ai_format(record, self._ai_pick_fields(Model, fields))[0]

    def _ai_tool_count_records(self, tool, model, filters=None, group_by=None):
        Model = self._ai_get_model(tool, model)
        domain = self._ai_domain(Model, filters)
        if not group_by:
            return {'model': model, 'count': Model.search_count(domain)}
        info = self._ai_query_fields_info(Model)
        base = str(group_by).split(':')[0]
        if base not in info or not Model._fields[base].groupable:
            raise ValueError(_('Cannot group by "%s".', group_by))
        self._ai_check_hop(Model, base)
        groups = self._ai_read_group(Model, domain, [group_by], ['__count'], limit=MAX_LIMIT, order='__count desc')
        result = []
        for key, count in groups:
            if isinstance(key, models.BaseModel):
                key = self._ai_display_name(key)
            elif hasattr(key, 'isoformat'):
                key = key.isoformat()
            result.append({'group': key, 'count': count})
        return {'model': model, 'count': Model.search_count(domain), 'groups': result}

    @api.model
    def _ai_read_group(self, Model, domain, group_by, specs, limit=None, order=None):
        """Rows of (group values..., aggregate values...) as tuples: a relation
        is a record, a date or time group the start of its period. ``specs``
        are '__count' or 'field:function'; ``order`` one of them or a group."""
        aliases = {}
        fields_spec = []
        for index, spec in enumerate(specs):
            name, _sep, function = spec.partition(':')
            if spec == '__count':
                name, function = 'id', 'count'
            aliases[spec] = 'om_ai_%s' % index
            fields_spec.append('%s:%s(%s)' % (aliases[spec], function, name))
        orderby = False
        if order:
            name, _sep, direction = order.partition(' ')
            orderby = '%s %s' % (aliases.get(name, name), direction or 'asc')
        rows = Model._read_group(domain, fields_spec, group_by, limit=limit, orderby=orderby, lazy=False)
        # periods of a date and time are cut in the user's time zone: their start
        # is given in that time zone, as it is shown in Odoo
        tz = self.env.context.get('tz')
        tz = pytz.timezone(tz) if tz in pytz.all_timezones_set else None
        result = []
        for row in rows:
            keys = []
            for spec in group_by:
                field = Model._fields[spec.split(':')[0]]
                value = row.get(spec)
                if field.type in ('date', 'datetime'):
                    start = (row.get('__range') or {}).get(spec, {}).get('from') if value else False
                    if not start:
                        value = False
                    elif field.type == 'date':
                        value = fields.Date.to_date(start[:10])
                    else:
                        value = fields.Datetime.to_datetime(start)
                        if tz:
                            value = pytz.utc.localize(value).astimezone(tz).replace(tzinfo=None)
                elif field.relational:
                    value = self.env[field.comodel_name].browse(value[0] if value else ())
                keys.append(value)
            result.append(tuple(keys) + tuple(row[aliases[spec]] for spec in specs))
        return result

    def _ai_group_key(self, key):
        if isinstance(key, models.BaseModel):
            return {'id': key.id, 'name': self._ai_display_name(key)} if key else False
        if hasattr(key, 'isoformat'):
            return key.isoformat()
        return key

    def _ai_tool_aggregate_records(self, tool, model, filters=None, group_by=None, aggregates=None, order=None,
                                   limit=50):
        Model = self._ai_get_model(tool, model)
        domain = self._ai_domain(Model, filters)
        info = self._ai_query_fields_info(Model)
        if isinstance(group_by, str):
            group_by = [group_by]
        group_by = list(group_by or [])[:3]
        for spec in group_by:
            base = str(spec).split(':')[0]
            if base not in info or not Model._fields[base].groupable:
                raise ValueError(_('Cannot group by "%s".', spec))
            self._ai_check_hop(Model, base)
        if isinstance(aggregates, str):
            aggregates = [aggregates]
        specs = ['__count']
        for spec in aggregates or []:
            name, _sep, function = str(spec).partition(':')
            function = function or 'sum'
            if name == '__count':
                continue
            if name not in info or not Model._fields[name].store:
                raise ValueError(_('Cannot aggregate "%s": it must be a stored field you may read.', name))
            if function not in AGGREGATE_FUNCTIONS:
                raise ValueError(_('Unknown aggregate "%(function)s". Use one of: %(functions)s',
                                   function=function, functions=', '.join(AGGREGATE_FUNCTIONS)))
            specs.append('%s:%s' % (name, function))
        order_spec = None
        if order and group_by:
            name, _sep, direction = str(order).strip().partition(' ')
            if name in specs or name in group_by:
                order_spec = '%s %s' % (name, 'desc' if direction.lower() == 'desc' else 'asc')
        limit = max(1, min(int(limit or 50), MAX_GROUPS))
        rows = self._ai_read_group(Model, domain, group_by, specs, limit=limit if group_by else None, order=order_spec)
        result = []
        for row in rows:
            entry = {spec: self._ai_group_key(value) for spec, value in zip(group_by, row[:len(group_by)], strict=True)}
            for spec, value in zip(specs, row[len(group_by):], strict=True):
                entry['count' if spec == '__count' else spec] = value
            result.append(entry)
        if not group_by:
            return {'model': model, 'totals': result[0] if result else {}}
        return {'model': model, 'groups': result, 'truncated': len(result) >= limit}

    # ------------------------------------------------------------------
    # Built-in tools that change data (the user confirms them)
    # ------------------------------------------------------------------
    def _ai_tool_create_records(self, tool, model, records=None, values=None):
        Model = self._ai_get_model(tool, model, 'create')
        if records is None and values is not None:
            records = [values]
        if isinstance(records, dict):
            records = [records]
        if not isinstance(records, list) or not records:
            raise ValueError(_('Give the records to create as a list of value objects.'))
        limit = self._ai_batch_limit()
        if len(records) > limit:
            raise ValueError(_('At most %s records per call.', limit))
        created = Model.create([self._ai_values(Model, vals) for vals in records])
        names = list(dict.fromkeys(name for row in records for name in row))
        self._ai_created(tool, created, names)
        if self.env.context.get('om_ai_trial'):
            info = self._ai_fields_info(Model)
            rows = self._ai_format(created, [name for name in names if name in info])
            return {'model': model, 'would_create': [dict(row, id=False) for row in rows]}
        return {'model': model, 'created': [{'id': rec.id, 'display_name': self._ai_display_name(rec)}
                                            for rec in created]}

    def _ai_tool_update_records(self, tool, model, record_ids, values):
        Model = self._ai_get_model(tool, model, 'write')
        records = self._ai_browse(Model, record_ids, 'write')
        vals = self._ai_values(Model, values)
        if self.env.context.get('om_ai_trial'):
            return {'model': model, 'would_update': self._ai_try_update(records, vals)}
        journal = self.env['om.ai.change']
        before = journal._snapshot(records, vals)
        records.write(vals)
        journal._log_update(tool, records, values, before)
        return {'model': model, 'updated': [{'id': rec.id, 'display_name': self._ai_display_name(rec)}
                                            for rec in records]}

    def _ai_tool_delete_records(self, tool, model, record_ids):
        Model = self._ai_get_model(tool, model, 'unlink')
        records = self._ai_browse(Model, record_ids, 'unlink')
        deleted = [{'id': rec.id, 'display_name': self._ai_display_name(rec)} for rec in records]
        if self.env.context.get('om_ai_trial'):
            records.unlink()
            return {'model': model, 'would_delete': deleted}
        journal = self.env['om.ai.change']
        rows = journal._prepare_delete(tool, records)
        records.unlink()
        journal.sudo().create(rows)
        return {'model': model, 'deleted': deleted}

    def _ai_try_update(self, records, vals):
        """Write on the records and return what changed."""
        info = self._ai_fields_info(records)
        names = [name for name in vals if name in info]
        before = {row['id']: row for row in self._ai_format(records, names)}
        records.write(vals)
        self.env.flush_all()
        changes = []
        for row in self._ai_format(records, names):
            old = before[row['id']]
            changed = {name: {'old': old[name], 'new': row[name]} for name in names if old[name] != row[name]}
            changes.append({'id': row['id'], 'display_name': row['display_name'], 'changes': changed})
        return changes

    def _ai_created(self, tool, records, names):
        """Check the records a tool created and keep them in the AI changes."""
        self._ai_check_records(records)
        if not self.env.context.get('om_ai_trial'):
            self.env['om.ai.change']._log_create(tool, records, names)

    def _ai_tool_post_message(self, tool, model, record_id, body, kind='note'):
        Model = self._ai_get_model(tool, model, 'post')
        if not hasattr(Model, 'message_post'):
            raise ValueError(_('Records of "%s" have no chatter.', model))
        record = self._ai_browse(Model, [record_id], 'read')
        text = str(body or '').strip()
        if not text:
            raise ValueError(_('The message is empty.'))
        html = Markup('<br/>').join(escape(line) for line in text.splitlines())
        message = record.message_post(
            body=html, message_type='comment',
            subtype_xmlid='mail.mt_comment' if kind == 'comment' else 'mail.mt_note')
        return {'model': model, 'record_id': record.id, 'message_id': message.id}

    # ------------------------------------------------------------------
    # Attachments
    # ------------------------------------------------------------------
    def _ai_attachment_info(self, attachment):
        return {
            'id': attachment.id,
            'name': attachment.name,
            'mimetype': attachment.mimetype,
            'size': attachment.file_size,
            'type': attachment.type,
            'create_date': fields.Datetime.to_string(attachment.create_date),
        }

    def _ai_tool_list_attachments(self, tool, model, record_id, limit=50):
        Model = self._ai_get_model(tool, model)
        record = self._ai_browse(Model, [record_id], 'read')
        attachments = self.env['ir.attachment'].search(
            [('res_model', '=', model), ('res_id', '=', record.id)],
            limit=max(1, min(int(limit or 50), 100)), order='id desc')
        return {'model': model, 'record_id': record.id,
                'attachments': [self._ai_attachment_info(att) for att in attachments]}

    def _ai_tool_read_attachment(self, tool, attachment_id):
        attachment = self.env['ir.attachment'].browse(int(attachment_id)).exists()
        if not attachment:
            raise MissingError(_('Attachment %s not found.', attachment_id))
        attachment.check_access_rights('read')
        attachment.check_access_rule('read')
        attachment.check('read')  # the record the file belongs to
        if attachment.res_model:
            Model = self._ai_get_model(tool, attachment.res_model)
            if attachment.res_id:
                self._ai_check_records(Model.browse(attachment.res_id))
        result = self._ai_attachment_info(attachment)
        if attachment.type == 'url':
            result['url'] = attachment.url
            return result
        if attachment.file_size > self._ai_attachment_limit():
            result['note'] = _('The file is larger than the limit of %s KB; its content is not returned.',
                               self._ai_attachment_limit() // 1024)
            return result
        mimetype = (attachment.mimetype or '').split(';')[0]
        if mimetype in IMAGE_MIMETYPES:
            result['image'] = {'mime_type': mimetype, 'data': base64.b64encode(attachment.raw or b'').decode()}
        elif mimetype.startswith('text/') or mimetype in TEXT_MIMETYPES:
            text = (attachment.raw or b'').decode('utf-8', errors='replace')
            result['text'] = text[:MAX_TEXT_CHARS]
            result['truncated'] = len(text) > MAX_TEXT_CHARS
        else:
            result['note'] = _('Only text and image files are returned; this is %s.', mimetype or 'binary')
        return result

    def _ai_tool_upload_attachment(self, tool, model, record_id, name, data, mimetype=None):
        Model = self._ai_get_model(tool, model, 'write')
        record = self._ai_browse(Model, [record_id], 'write')
        try:
            raw = base64.b64decode(str(data or ''), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError(_('The data must be base64 encoded.')) from None
        if not raw:
            raise ValueError(_('The file is empty.'))
        if len(raw) > self._ai_attachment_limit():
            raise ValueError(_('The file is larger than the limit of %s KB.',
                               self._ai_attachment_limit() // 1024))
        vals = {'name': str(name or 'file'), 'raw': raw, 'res_model': model, 'res_id': record.id}
        if mimetype:
            vals['mimetype'] = str(mimetype)
        attachment = self.env['ir.attachment'].create(vals)
        return self._ai_attachment_info(attachment)

    # ------------------------------------------------------------------
    # Context and server actions
    # ------------------------------------------------------------------
    def _ai_tool_current_user(self, tool):
        user = self.env.user
        now = fields.Datetime.now()
        return {
            'user': {'id': user.id, 'name': user.name, 'login': user.login},
            'company': {'id': self.env.company.id, 'name': self.env.company.name},
            'active_companies': [{'id': company.id, 'name': company.name} for company in self.env.companies],
            'allowed_companies': [{'id': company.id, 'name': company.name} for company in user.company_ids],
            'tz': user.tz or 'UTC',
            'lang': user.lang,
            'now_utc': fields.Datetime.to_string(now),
            'today': fields.Date.to_string(fields.Date.context_today(self.with_context(tz=user.tz))),
        }

    def _ai_tool_server_action(self, tool, record_ids=None, **arguments):
        action = tool.sudo().server_action_id
        if not action:
            raise UserError(_('The tool %s has no server action.', tool.code))
        context = {'ai_arguments': arguments, 'ai_tool': tool.code}
        model_name = action.model_id.model
        if model_name:
            Model = self._ai_get_model(tool, model_name, 'method')
            context['active_model'] = model_name
            if record_ids:
                records = self._ai_browse(Model, record_ids, 'read')
                context.update(active_ids=records.ids, active_id=records[:1].id)
        result = self.env['ir.actions.server'].browse(action.id).with_context(**context).run()
        if isinstance(result, dict) and result.get('type'):
            return {'done': True, 'action': {'type': result.get('type'), 'name': result.get('name')}}
        try:
            json.dumps(result)
        except (TypeError, ValueError):
            result = str(result)
        return {'done': True, 'result': result or False}
