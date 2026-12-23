from odoo import api, fields, models


class OmAiToolTest(models.TransientModel):
    _inherit = 'om.ai.tool.test'

    channel = fields.Selection(selection_add=[('mcp', 'AI App (MCP)')], ondelete={'mcp': 'cascade'})
    mcp_enabled = fields.Boolean(related='tool_id.mcp_enabled')
    client_id = fields.Many2one('om.mcp.oauth.client', string='As App',
                                help='Apply the limits of this app. Empty: the limits of a connection with an MCP key.')

    @api.model
    def default_get(self, fields):
        values = super().default_get(fields)
        tool = self.env['om.ai.tool'].browse(values.get('tool_id') or self.env.context.get('default_tool_id'))
        if tool.mcp_enabled and 'channel' in fields:
            values['channel'] = 'mcp'
        return values

    def _get_tool(self):
        """For an AI app: with the model permissions and the limits too."""
        if self.channel != 'mcp':
            return super()._get_tool()
        tool = self.tool_id.with_env(self.env(su=False)).with_context(
            om_ai_test=True, om_mcp_test=True, om_mcp_test_client_id=self.client_id.id or False)
        if tool not in tool._mcp_get_tools():
            return tool, self.env._('AI apps do not get this tool: no model permission or limit allows it, or it is '
                                    'not available to MCP clients, to this company or to your groups.')
        return tool, None

    def _run_trial(self, tool, arguments):
        if self.channel != 'mcp':
            return super()._run_trial(tool, arguments)
        return tool._mcp_dry_run({key: value for key, value in arguments.items() if key != 'dry_run'})

    def _run_real(self, tool, arguments):
        if self.channel != 'mcp':
            return super()._run_real(tool, arguments)
        if not tool.sudo().read_only and not arguments.get('dry_run') and \
                self.env['om.mcp.approval']._mcp_reason(tool.sudo(), arguments):
            return 'pending', {'note': self.env._('Nothing was done: this call waits for an approval when an AI app '
                                                  'makes it. Tick Undo the Changes to see what it would do.')}
        return tool._mcp_execute(arguments)
