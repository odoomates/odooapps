import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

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


class OmMcpModelAccess(models.Model):
    """What MCP clients may do on a model. Models that are not listed are not
    available through MCP. The access rights and record rules of the user
    always apply on top of these permissions."""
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
    note = fields.Char()

    _model_unique = models.Constraint('UNIQUE(model_id)', 'A model may be listed only once.')

    @api.constrains('allowed_methods')
    def _check_allowed_methods(self):
        for access in self:
            for name in access._get_allowed_methods():
                if not METHOD_NAME.match(name) or name in FORBIDDEN_METHODS or name.startswith(FORBIDDEN_PREFIXES):
                    raise ValidationError(self.env._('The method "%(method)s" may not be called by AI apps.',
                                                     method=name))

    def _get_allowed_methods(self):
        self.ensure_one()
        return [name for name in re.split(r'[\s,;]+', self.allowed_methods or '') if name]

    @api.model
    def _approval_methods(self, model_name):
        """Business methods of a model whose calls need an approval."""
        access = self.sudo().search(Domain('model', '=', model_name), limit=1)
        return [name for name in re.split(r'[\s,;]+', access.approval_methods or '') if name]

    @api.model
    def _get_permissions(self):
        """{model name: set of allowed operations} of the active permissions;
        'call' means business methods may be called."""
        result = {}
        for access in self.sudo().search([('model_id', '!=', False)]):
            ops = {op for op, fname in OPERATION_FIELDS.items() if access[fname]}
            if ops - {'read'}:
                ops.add('read')
            if access.perm_method and access._get_allowed_methods():
                ops.add('call')
            result[access.model] = ops
        return result

    @api.model
    def _allowed_methods(self, model_name):
        """Business methods of a model AI apps may call."""
        access = self.sudo().search(Domain('model', '=', model_name), limit=1)
        if not access or not access.perm_method:
            return []
        return access._get_allowed_methods()

    @api.model
    def _allows_secret_fields(self, model_name):
        access = self.sudo().search(Domain('model', '=', model_name), limit=1)
        return bool(access.allow_secret_fields)

    @api.model
    def _allows(self, model_name, operation):
        access = self.sudo().search(Domain('model', '=', model_name), limit=1)
        fname = OPERATION_FIELDS.get(operation)
        if not access or not fname:
            return False
        return bool(access[fname] or (operation == 'read' and any(
            access[name] for name in OPERATION_FIELDS.values())))
