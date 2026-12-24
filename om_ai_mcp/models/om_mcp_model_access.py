import re

from odoo import _, api, fields, models, tools
from odoo.exceptions import ValidationError
from odoo.osv import expression
from odoo.tools.safe_eval import datetime, dateutil, safe_eval, time

from odoo.addons.om_ai.models.om_ai_tool import BLOCKED_MODEL_PREFIXES

METHOD_NAME = re.compile(r'^[a-z][a-z0-9_]{0,99}$')
# methods that read or change records in bulk: the record tools do that with
# their own checks, so call_model_method never runs them
FORBIDDEN_METHODS = frozenset((
    'browse', 'check_access', 'copy', 'copy_data', 'copy_multi', 'create', 'default_get', 'ensure_one', 'exists',
    'export_data', 'fields_get', 'filtered', 'filtered_domain', 'flush_model', 'flush_recordset', 'get_metadata',
    'grouped', 'invalidate_model', 'invalidate_recordset', 'load', 'mapped', 'modified', 'name_create',
    'name_search', 'new', 'onchange', 'read', 'read_group', 'search', 'search_count', 'search_fetch',
    'search_read', 'sorted', 'sudo', 'unlink', 'update', 'with_company', 'with_context', 'with_env',
    'with_prefetch', 'with_user', 'write',
))
FORBIDDEN_PREFIXES = ('web_', 'with_', 'check_', 'search_', 'read_', 'fields_', 'name_', 'get_view', 'sudo',
                      'invalidate_', 'flush_', 'export_', 'import_')

OPERATION_FIELDS = {
    'read': 'perm_read',
    'create': 'perm_create',
    'write': 'perm_write',
    'post': 'perm_write',
    'unlink': 'perm_unlink',
    'method': 'perm_method',
}

# what the models that are not listed allow when AI apps may use everything the user may use
RIGHTS_OPERATIONS = {
    'read': frozenset(('read',)),
    'write': frozenset(('read', 'create', 'write', 'post')),
    'delete': frozenset(('read', 'create', 'write', 'post', 'unlink')),
}
# models that must be listed to be used, whatever the user may do: the permissions of
# the AI apps, sign-ins and private keys
UNLISTED_CLOSED = ('om.mcp.', 'om.access.', 'om.backup.', 'auth_totp.', 'res.company.ldap', 'mail.guest',
                   'mail.ice.server', 'mail.partner.device', 'mail.notification.web.push',
                   'google.calendar.credentials', 'microsoft.calendar.credentials', 'l10n_es_edi.certificate',
                   'l10n_es_edi_facturae.certificate', 'l10n_es_edi_verifactu.certificate',
                   'account_edi_proxy_client.user', 'l10n_eg_edi.thumb.drive', 'pos_mercury.configuration')
# models that must be listed to be changed: users and their roles, the models that hold
# rules or code, and the accounts of other systems
UNLISTED_READ_ONLY = ('res.users', 'res.groups', 'mail.template', 'sms.template',
                      'gamification.goal.definition', 'data_recycle.model', 'theme.ir.', 'approval.rule',
                      'approval.step', 'approval.button', 'approval.delegation', 'om.workflow',
                      'om.restrict.', 'om.user.audit.', 'om.data.remove', 'om.pen.', 'om.whatsapp.account',
                      'om.shopify.store', 'om.woocommerce.store', 'om.magento.store', 'om.foodics.backend')
# keys and codes whose names tell less than those of SECRET_FIELD: kept out of the models
# that are not listed
UNLISTED_SECRET_FIELD = re.compile(
    r'rtoken$|(^|_)pin$|(consumer|device|kiosk|openexchangerates|shared|migration|app)_key')

NO_PROTECTION = {'hidden': frozenset(), 'masked': frozenset(), 'domains': ()}


def allowed_operations(line):
    """Operations ticked on a model permission or on a line of a limit: any of
    them lets the app read too."""
    ops = {op for op, fname in OPERATION_FIELDS.items() if line[fname]}
    return ops | {'read'} if ops else ops


class OmMcpModelAccess(models.Model):
    """What MCP clients may do on a model. Models that are not listed are not
    available through MCP, or follow the access rights of the user when the
    settings say so. The access rights and record rules of the user always
    apply on top of these permissions."""
    _name = 'om.mcp.model.access'
    _description = 'MCP Model Permission'
    _order = 'model, id'
    _rec_name = 'model_id'

    model_id = fields.Many2one('ir.model', required=True, ondelete='cascade', index=True,
                               domain=[('transient', '=', False)])
    model = fields.Char(related='model_id.model', string='Technical Name', store=True)
    active = fields.Boolean(default=True)
    perm_read = fields.Boolean(string='Read', default=True)
    perm_create = fields.Boolean(string='Create')
    perm_write = fields.Boolean(string='Write', help='Update records, post in the chatter and attach files.')
    perm_unlink = fields.Boolean(string='Delete')
    perm_method = fields.Boolean(string='Server Actions',
                                 help='Run the server actions given to the AI as tools, the ready-made business tools '
                                      'and the business methods listed on this line.')
    allowed_methods = fields.Char(
        string='Business Methods',
        help='Public methods of the model AI apps may call with the call_model_method tool, separated by commas, '
             'e.g. action_confirm, action_cancel. Needs Server Actions. Methods that start with an underscore and '
             'the generic read, create, write and delete methods are never allowed.')
    approval_methods = fields.Char(
        string='Methods to Approve',
        help='Business methods that delete or cancel records, separated by commas: when MCP deletions need an '
             'approval, their calls wait for an AI administrator. Methods whose name says unlink, delete, remove, '
             'cancel or purge always wait.')
    allow_secret_fields = fields.Boolean(
        string='Secret Fields',
        help='Also return the fields whose name looks like a secret (password, token, API key...). They are left '
             'out of what AI apps read unless this is ticked.')
    hidden_field_ids = fields.Many2many(
        'ir.model.fields', 'om_mcp_model_access_hidden_rel', 'access_id', 'field_id', string='Hidden Fields',
        help='AI apps never see these fields: they are left out of what they read, filter, sort, group and change, '
             'also through related fields and linked records.')
    masked_field_ids = fields.Many2many(
        'ir.model.fields', 'om_mcp_model_access_masked_rel', 'access_id', 'field_id', string='Masked Fields',
        help='AI apps see that these fields are filled, and the last 4 characters of long texts, never the whole '
             'value. They cannot filter, sort or group on them.')
    record_domain = fields.Char(
        string='Records', help='AI apps reach only the records that match. Empty for every record the user may see. '
                               'The filter may use user, company_id and company_ids.')
    allow_reports = fields.Boolean(
        string='Print Reports', help='A printed report may show hidden or masked fields. When fields are hidden or '
                                     'masked, only the reports of the models with this ticked are available.')
    note = fields.Char()

    _sql_constraints = [
        ('model_unique', 'UNIQUE(model_id)', 'A model may be listed only once.'),
    ]

    @api.constrains('allowed_methods')
    def _check_allowed_methods(self):
        for access in self:
            for name in access._get_allowed_methods():
                if not METHOD_NAME.match(name) or name in FORBIDDEN_METHODS or name.startswith(FORBIDDEN_PREFIXES):
                    raise ValidationError(_('The method "%(method)s" may not be called by AI apps.',
                                            method=name))

    @api.constrains('model_id', 'hidden_field_ids', 'masked_field_ids', 'record_domain')
    def _check_protection(self):
        for access in self:
            self._validate_protection(access)

    @api.onchange('model_id')
    def _onchange_model_id(self):
        for access in self:
            access.hidden_field_ids = access.hidden_field_ids.filtered(lambda f: f.model_id == access.model_id)
            access.masked_field_ids = access.masked_field_ids.filtered(lambda f: f.model_id == access.model_id)

    @api.model_create_multi
    def create(self, vals_list):
        self.clear_caches()
        return super().create(vals_list)

    def write(self, vals):
        self.clear_caches()
        return super().write(vals)

    def unlink(self):
        self.clear_caches()
        return super().unlink()

    # ------------------------------------------------------------------
    # Hidden and masked fields, record filters
    # ------------------------------------------------------------------
    @api.model
    def _validate_protection(self, line):
        """Check the fields and the record filter of a permission or a limit line."""
        line = line.sudo()
        if (line.hidden_field_ids | line.masked_field_ids).filtered(lambda field: field.model_id != line.model_id):
            raise ValidationError(_('The hidden and masked fields must be fields of %s.', line.model_id.name))
        if not line.record_domain or line.model_id.model not in self.env:
            return
        try:
            self.env[line.model_id.model].sudo().search_count(self._eval_record_domain(line.record_domain), limit=1)
        except Exception as error:
            raise ValidationError(_('The record filter of %(model)s is not valid: %(error)s',
                                    model=line.model_id.name, error=error)) from None

    @api.model
    def _eval_record_domain(self, text):
        return expression.normalize_domain(safe_eval(text or '[]', {
            'uid': self.env.uid,
            'user': self.env.user.sudo(),
            'company_id': self.env.company.id,
            'company_ids': self.env.companies.ids,
            'time': time,
            'datetime': datetime,
            'relativedelta': dateutil.relativedelta.relativedelta,
            'context_today': lambda: fields.Date.context_today(self),
        }))

    @api.model
    def _line_protection(self, line):
        return {
            'hidden': frozenset(line.hidden_field_ids.mapped('name')),
            'masked': frozenset(line.masked_field_ids.mapped('name')),
            'domains': (line.record_domain,) if line.record_domain and line.record_domain.strip() != '[]' else (),
        }

    @api.model
    @tools.ormcache()
    def _protection_data(self):
        """{model: protection} of the active permissions."""
        return {access.model: dict(self._line_protection(access), reports=access.allow_reports)
                for access in self.sudo().search([])}

    @api.model
    def _protection(self, model_name):
        """Hidden fields, masked fields and record filters of a model for this
        connection: those of the model permission and of the limits together."""
        parts = [self._protection_data().get(model_name) or NO_PROTECTION]
        parts += [limit['lines'][model_name] for limit in self.env['om.mcp.limit']._current()
                  if model_name in limit['lines']]
        hidden = frozenset().union(*(part['hidden'] for part in parts))
        return {
            'hidden': hidden,
            'masked': frozenset().union(*(part['masked'] for part in parts)) - hidden,
            'domains': tuple(domain for part in parts for domain in part['domains']),
        }

    @api.model
    def _protects_fields(self):
        """Whether some field of some model is hidden or masked for this connection."""
        lines = list(self._protection_data().values())
        for limit in self.env['om.mcp.limit']._current():
            lines += limit['lines'].values()
        return any(line['hidden'] or line['masked'] for line in lines)

    @api.model
    def _allows_reports(self, model_name):
        return not self._protects_fields() or bool((self._protection_data().get(model_name) or {}).get('reports'))

    def action_open_form(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('MCP Model Permissions'), 'res_model': self._name,
                'res_id': self.id, 'views': [(False, 'form')], 'target': 'current'}

    def _get_allowed_methods(self):
        self.ensure_one()
        return [name for name in re.split(r'[\s,;]+', self.allowed_methods or '') if name]

    @api.model
    def _approval_methods(self, model_name):
        """Business methods of a model whose calls need an approval."""
        access = self.sudo().search([('model', '=', model_name)], limit=1)
        return [name for name in re.split(r'[\s,;]+', access.approval_methods or '') if name]

    @api.model
    def _get_permissions(self):
        """{model name: set of allowed operations} of the active permissions;
        'call' means business methods may be called."""
        result = {}
        Limit = self.env['om.mcp.limit']
        for access in self.sudo().search([('model_id', '!=', False)]):
            ops = {op for op in allowed_operations(access) if Limit._allows(access.model, op)}
            if 'method' in ops and access._get_allowed_methods():
                ops.add('call')
            result[access.model] = ops
        level = self._rights_level()
        if level:
            listed = self._listed_models()
            for model_name, Model in self.env.items():
                if model_name in listed or Model._abstract or Model._transient:
                    continue
                ops = {op for op in self._rights_operations(model_name, level)
                       if Model.check_access_rights('write' if op == 'post' else op, raise_exception=False)
                       and Limit._allows(model_name, op)}
                if 'read' in ops:
                    result[model_name] = ops
        return result

    # ------------------------------------------------------------------
    # Models that are not listed: the rights of the user
    # ------------------------------------------------------------------
    @api.model
    def _rights_level(self):
        """The most AI apps may do on the models that are not listed ('read',
        'write' or 'delete'), or None when only the listed models are open."""
        params = self.env['ir.config_parameter'].sudo()
        if params.get_str('om_ai_mcp.access_mode') != 'rights':
            return None
        level = params.get_str('om_ai_mcp.rights_level')
        return level if level in RIGHTS_OPERATIONS else 'read'

    @api.model
    def _listed_models(self):
        """Models with a permission, the archived ones too: those stay closed."""
        rows = self.sudo().with_context(active_test=False)._read_group([], ['model'], ['model'])
        return {row['model'] for row in rows}

    @api.model
    def _follows_rights(self, model_name):
        """Whether the model is not listed and open with the rights of the user."""
        return bool(self._rights_level()) and model_name not in self._listed_models()

    @api.model
    def _rights_operations(self, model_name, level):
        """Operations of a model that is not listed, before the access rights of
        the user, that the tools check."""
        if model_name not in self.env or model_name.startswith(BLOCKED_MODEL_PREFIXES + UNLISTED_CLOSED):
            return frozenset()
        parents = self.env[model_name]._inherits
        if model_name.startswith(UNLISTED_READ_ONLY) or any(
                parent.startswith(BLOCKED_MODEL_PREFIXES) for parent in parents):
            return RIGHTS_OPERATIONS['read']
        return RIGHTS_OPERATIONS[level]

    @api.model
    def _allowed_methods(self, model_name):
        """Business methods of a model AI apps may call."""
        access = self.sudo().search([('model', '=', model_name)], limit=1)
        if not access or not access.perm_method or not self.env['om.mcp.limit']._allows(model_name, 'method'):
            return []
        return access._get_allowed_methods()

    @api.model
    def _allows_secret_fields(self, model_name):
        access = self.sudo().search([('model', '=', model_name)], limit=1)
        return bool(access.allow_secret_fields)

    @api.model
    def _allows(self, model_name, operation):
        """Whether the model permission allows the operation. The limits of the
        app or the user are checked by om.mcp.limit."""
        access = self.sudo().with_context(active_test=False).search([('model', '=', model_name)], limit=1)
        if access:
            return access.active and operation in allowed_operations(access)
        level = self._rights_level()
        return bool(level) and operation in self._rights_operations(model_name, level)
