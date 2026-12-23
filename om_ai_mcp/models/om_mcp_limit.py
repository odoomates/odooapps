from odoo import api, fields, models

from .om_mcp_model_access import allowed_operations

MASK = '••••'


def mask_value(field, value):
    """What AI apps see of a masked field: that it is filled, and the end of a
    long text."""
    if field.type in ('integer', 'float', 'monetary', 'boolean'):
        return MASK
    if not value:
        return False
    if isinstance(value, str) and field.type in ('char', 'text') and len(value) > 8:
        return MASK + value[-4:]
    return MASK


class OmMcpLimit(models.Model):
    """What some AI apps or some users may do, below the model permissions. A
    limit only takes rights away; when several limits match a connection, all of
    them apply."""
    _name = 'om.mcp.limit'
    _description = 'MCP Limit'
    _order = 'name, id'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    connection = fields.Selection([
        ('all', 'Every connection'),
        ('apps', 'Chosen OAuth apps'),
        ('keys', 'Connections with an MCP key'),
    ], string='Applies To', default='all', required=True)
    client_ids = fields.Many2many('om.mcp.oauth.client', 'om_mcp_limit_client_rel', 'limit_id', 'client_id',
                                  string='Apps')
    user_ids = fields.Many2many('res.users', 'om_mcp_limit_user_rel', 'limit_id', 'user_id', string='Users',
                                domain=[('share', '=', False)])
    group_ids = fields.Many2many('res.groups', 'om_mcp_limit_group_rel', 'limit_id', 'group_id', string='Groups')
    read_only = fields.Boolean(help='These connections may only read, whatever the lines say.')
    other_models = fields.Selection([
        ('keep', 'Keep their model permission'),
        ('none', 'Are out of reach'),
    ], string='Models Not Listed', default='keep', required=True)
    line_ids = fields.One2many('om.mcp.limit.line', 'limit_id', string='Models', copy=True)
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        self.env.transaction.invalidate_ormcache()
        return super().create(vals_list)

    def write(self, vals):
        self.env.transaction.invalidate_ormcache()
        return super().write(vals)

    def unlink(self):
        self.env.transaction.invalidate_ormcache()
        return super().unlink()

    def action_add_models(self):
        """Add the models of the model permissions that are not listed yet, with
        what they allow, to untick from there."""
        self.ensure_one()
        listed = self.line_ids.model_id
        accesses = self.env['om.mcp.model.access'].search([('model_id', 'not in', listed.ids)])
        names = ('perm_read', 'perm_create', 'perm_write', 'perm_unlink', 'perm_method')
        self.env['om.mcp.limit.line'].create([
            dict({name: access[name] for name in names}, limit_id=self.id, model_id=access.model_id.id)
            for access in accesses])
        return True

    # ------------------------------------------------------------------
    # The limits of the current connection
    # ------------------------------------------------------------------
    @api.model
    @api.ormcache()
    def _limit_data(self):
        Access = self.env['om.mcp.model.access']
        return tuple({
            'connection': limit.connection,
            'clients': frozenset(limit.with_context(active_test=False).client_ids.ids),
            'users': frozenset(limit.with_context(active_test=False).user_ids.ids),
            'groups': frozenset(limit.group_ids.ids),
            'read_only': limit.read_only,
            'others': limit.other_models,
            'lines': {line.model: dict(Access._line_protection(line), ops=frozenset(allowed_operations(line)))
                      for line in limit.line_ids},
        } for limit in self.sudo().search([]))

    @api.model
    def _current(self):
        """The limits that match the user and the app of this call."""
        limits = self._limit_data()
        context = self.env.context
        if not limits or not self.env['om.ai.tool']._ai_mcp_context():
            return []
        client_id = context.get('om_mcp_test_client_id')
        if context.get('om_mcp_grant_id'):
            client_id = self.env['om.mcp.oauth.grant'].sudo().browse(context['om_mcp_grant_id']).client_id.id
        groups = set(self.env.user.all_group_ids.ids)
        result = []
        for limit in limits:
            if limit['connection'] == 'apps' and client_id not in limit['clients']:
                continue
            if limit['connection'] == 'keys' and client_id:
                continue
            if (limit['users'] or limit['groups']) and self.env.uid not in limit['users'] \
                    and not limit['groups'] & groups:
                continue
            result.append(limit)
        return result

    @api.model
    def _read_only(self):
        return any(limit['read_only'] for limit in self._current())

    @api.model
    def _allows(self, model_name, operation):
        """Whether every limit of this connection leaves the operation."""
        for limit in self._current():
            if limit['read_only'] and operation != 'read':
                return False
            line = limit['lines'].get(model_name)
            if line and operation not in line['ops']:
                return False
            if not line and limit['others'] == 'none':
                return False
        return True


class OmMcpLimitLine(models.Model):
    _name = 'om.mcp.limit.line'
    _description = 'MCP Limit of a Model'
    _order = 'model, id'
    _rec_name = 'model_id'

    limit_id = fields.Many2one('om.mcp.limit', required=True, ondelete='cascade', index=True)
    model_id = fields.Many2one('ir.model', required=True, ondelete='cascade',
                               domain=[('transient', '=', False)])
    model = fields.Char(related='model_id.model', string='Technical Name', store=True)
    perm_read = fields.Boolean(string='Read', default=True)
    perm_create = fields.Boolean(string='Create')
    perm_write = fields.Boolean(string='Write')
    perm_unlink = fields.Boolean(string='Delete')
    perm_method = fields.Boolean(string='Server Actions')
    hidden_field_ids = fields.Many2many('ir.model.fields', 'om_mcp_limit_line_hidden_rel', 'line_id', 'field_id',
                                        string='Hidden Fields',
                                        help='Hidden from these connections, on top of the model permission.')
    masked_field_ids = fields.Many2many('ir.model.fields', 'om_mcp_limit_line_masked_rel', 'line_id', 'field_id',
                                        string='Masked Fields',
                                        help='Masked for these connections, on top of the model permission.')
    record_domain = fields.Char(string='Records', help='These connections reach only the records that match.')

    _model_unique = models.Constraint('UNIQUE(limit_id, model_id)', 'A model may be listed only once in a limit.')

    @api.constrains('model_id', 'hidden_field_ids', 'masked_field_ids', 'record_domain')
    def _check_protection(self):
        for line in self:
            self.env['om.mcp.model.access']._validate_protection(line)

    @api.model_create_multi
    def create(self, vals_list):
        self.env.transaction.invalidate_ormcache()
        return super().create(vals_list)

    def write(self, vals):
        self.env.transaction.invalidate_ormcache()
        return super().write(vals)

    def unlink(self):
        self.env.transaction.invalidate_ormcache()
        return super().unlink()
