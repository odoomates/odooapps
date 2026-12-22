from odoo import fields, models
from odoo.exceptions import AccessError
from odoo.http import request

from odoo.addons.base.models.res_users import check_identity

from ..models.res_users_apikeys import MCP_SCOPES


class ResUsersApikeysDescription(models.TransientModel):
    _inherit = 'res.users.apikeys.description'

    scope = fields.Selection([('mcp', 'MCP'), ('mcp_read', 'MCP (read only)')],
                             help='Empty for a standard API key; an MCP key only works on the MCP endpoint.')
    mcp_access = fields.Selection([('all', 'All APIs'), ('mcp', 'MCP only'), ('mcp_read', 'MCP only, read only')],
                                  string='Access', default='all', required=True,
                                  help='An MCP key only works on the MCP endpoint of AI apps.')

    def _mcp_scope(self):
        """The MCP scope of the key to make: set by the Connect page, or chosen in the dialog."""
        self.ensure_one()
        return self.scope or (self.mcp_access if self.mcp_access in MCP_SCOPES else False)

    @check_identity
    def make_key(self):
        if not any(desc._mcp_scope() for desc in self):
            return super().make_key()
        self.check_access_make_key()
        description = self.sudo()
        scope = self._mcp_scope()
        key = self.env['res.users.apikeys']._generate(scope, description.name, self.expiration_date)
        base_url = ((request and request.httprequest.url_root) or '<Your URL>').rstrip('/')
        description.unlink()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.users.apikeys.show',
            'name': self.env._('Save your API Key'),
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_key': key,
                'default_scope': scope,
                'default_base_url': base_url,
            },
        }

    def check_access_make_key(self):
        res = super().check_access_make_key()
        if any(desc._mcp_scope() for desc in self) and not self.env.user.has_group('om_ai_mcp.group_mcp_user'):
            raise AccessError(self.env._('Only MCP users can create MCP keys. Ask your administrator for the '
                                         'MCP Server / MCP User access.'))
        return res


class ResUsersApikeysShow(models.AbstractModel):
    _inherit = 'res.users.apikeys.show'

    scope = fields.Char(readonly=True)
    base_url = fields.Char(readonly=True)
