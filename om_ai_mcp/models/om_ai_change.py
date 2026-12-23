from odoo import api, models


class OmAiChange(models.Model):
    _inherit = 'om.ai.change'

    @api.model
    def _app_name(self):
        """The connected app, or the name of the MCP key."""
        context = self.env.context
        if context.get('om_mcp_grant_id'):
            grant = self.env['om.mcp.oauth.grant'].sudo().browse(context['om_mcp_grant_id'])
            return grant.client_name or self.env._('AI App')
        if context.get('om_mcp_key_id'):
            key = self.env['res.users.apikeys'].sudo().browse(context['om_mcp_key_id']).exists()
            return key.name or self.env._('MCP Key')
        return super()._app_name()
