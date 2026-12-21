from odoo import api, fields, models

from odoo.addons.om_ai.models.om_ai_tool import BLOCKED_MODEL_PREFIXES

PERMISSIONS = ('perm_create', 'perm_write', 'perm_unlink', 'perm_method')


class OmMcpModelAccessWizard(models.TransientModel):
    """Open many models to AI apps at once."""
    _name = 'om.mcp.model.access.wizard'
    _description = 'Add MCP Model Permissions'

    model_ids = fields.Many2many('ir.model', string='Models', domain=lambda self: self._domain_model_ids())
    perm_create = fields.Boolean(string='Create')
    perm_write = fields.Boolean(string='Write')
    perm_unlink = fields.Boolean(string='Delete')
    perm_method = fields.Boolean(string='Server Actions')
    update_existing = fields.Boolean(string='Update Listed Models',
                                     help='Set these permissions on the models already listed too. Otherwise '
                                          'they are left as they are.')

    @api.model
    def _domain_model_ids(self):
        abstract = [name for name, model in self.env.registry.items() if model._abstract]
        domain = [('transient', '=', False), ('model', 'not in', abstract)]
        for prefix in BLOCKED_MODEL_PREFIXES:
            domain += ['!', ('model', '=like', prefix.replace('_', '\\_') + '%')]
        return domain

    def _allowed_models(self):
        """The chosen models that hold records and are not technical."""
        self.ensure_one()
        return self.model_ids.filtered(
            lambda model: model.model in self.env and not model.model.startswith(BLOCKED_MODEL_PREFIXES)
            and not self.env[model.model]._abstract and not self.env[model.model]._transient)

    def action_apply(self):
        self.ensure_one()
        Access = self.env['om.mcp.model.access'].with_context(active_test=False)
        values = {name: self[name] for name in PERMISSIONS}
        values.update(perm_read=True, active=True)
        models_ = self._allowed_models()
        existing = Access.search([('model_id', 'in', models_.ids)])
        if self.update_existing:
            existing.write(values)
        Access.create([dict(values, model_id=model.id) for model in models_ - existing.model_id])
        return self.env['ir.actions.act_window']._for_xml_id('om_ai_mcp.om_mcp_model_access_action')
