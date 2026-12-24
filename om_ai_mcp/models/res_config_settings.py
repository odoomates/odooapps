from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .om_mcp_server import parse_networks


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_ai_mcp_enabled = fields.Boolean(string='MCP Server', config_parameter='om_ai_mcp.enabled')
    om_ai_mcp_access_mode = fields.Selection([
        ('listed', 'Only the listed models'),
        ('rights', 'Everything the user may use'),
    ], string='AI Apps May Use', config_parameter='om_ai_mcp.access_mode', default='listed', required=True,
        help='Only the listed models: the models of the model permissions, nothing else. Everything the user may use: '
             'the access rights and record rules of the user decide, and the model permissions are the exceptions.')
    om_ai_mcp_rights_level = fields.Selection([
        ('read', 'Read only'),
        ('write', 'Read, create and change'),
        ('delete', 'Read, create, change and delete'),
    ], string='At Most', config_parameter='om_ai_mcp.rights_level', default='read', required=True,
        help='The most AI apps may do on the models that are not in the model permissions.')
    om_ai_mcp_allowed_networks = fields.Char(
        string='MCP Allowed Networks', config_parameter='om_ai_mcp.allowed_networks',
        help='Addresses and networks that may reach the MCP server, separated by commas, e.g. 203.0.113.7, '
             '10.0.0.0/8. Empty for any address.')
    om_ai_mcp_max_answer_kb = fields.Integer(
        string='MCP Answer Size (KB)', config_parameter='om_ai_mcp.max_answer_kb', default=0,
        help='Largest answer of a tool or a resource, without pictures and files. 0 for no limit.')
    om_ai_mcp_log_content = fields.Boolean(
        string='Log Requests and Answers', config_parameter='om_ai_mcp.log_content',
        help='Keep what the AI apps asked and what Odoo answered in the MCP log. Only AI administrators see it.')
    om_ai_mcp_rate_limit = fields.Integer(string='MCP Requests per Window', config_parameter='om_ai_mcp.rate_limit',
                                          default=120)
    om_ai_mcp_rate_window = fields.Integer(string='MCP Rate Window (seconds)', config_parameter='om_ai_mcp.rate_window',
                                           default=60)
    om_ai_mcp_batch_limit = fields.Integer(string='MCP Records per Call', config_parameter='om_ai_mcp.batch_limit',
                                           default=20)
    om_ai_mcp_log_keep_days = fields.Integer(string='Keep MCP Logs (days)', config_parameter='om_ai_mcp.log_keep_days',
                                             default=90)
    om_ai_mcp_allowed_origins = fields.Char(string='MCP Allowed Origins', config_parameter='om_ai_mcp.allowed_origins',
                                            help='Browser origins allowed to call the MCP server, separated by commas, '
                                                 'e.g. http://localhost:6274. Apps that are not browsers send no '
                                                 'origin and are always allowed.')
    om_ai_mcp_instructions = fields.Char(string='MCP Instructions', config_parameter='om_ai_mcp.instructions',
                                         help='Extra instructions sent to the AI apps when they connect.')
    om_ai_mcp_oauth_enabled = fields.Boolean(string='MCP OAuth Sign-In', config_parameter='om_ai_mcp.oauth_enabled')
    om_ai_mcp_oauth_registration = fields.Boolean(string='MCP App Registration',
                                                  config_parameter='om_ai_mcp.oauth_registration')
    om_ai_mcp_oauth_registration_approval = fields.Boolean(
        string='Approve Registered Apps', config_parameter='om_ai_mcp.oauth_registration_approval',
        help='Apps that register themselves wait until an administrator approves them.')
    om_ai_mcp_oauth_access_minutes = fields.Integer(string='MCP Access Token Minutes', default=60,
                                                    config_parameter='om_ai_mcp.oauth_access_minutes')
    om_ai_mcp_oauth_refresh_days = fields.Integer(string='MCP Connection Days', default=30,
                                                  config_parameter='om_ai_mcp.oauth_refresh_days')
    om_ai_mcp_text_limit = fields.Integer(string='MCP Text Length', config_parameter='om_ai_mcp.text_limit',
                                          default=2000,
                                          help='Most characters of a text field returned in lists of records. '
                                               'read_record returns the fields it names in full.')
    om_ai_mcp_link_hours = fields.Integer(string='MCP Download Link Hours', config_parameter='om_ai_mcp.link_hours',
                                          default=1, help='How long a download link given to an AI app works (1 to '
                                                          '1008 hours).')
    om_ai_mcp_max_body_mb = fields.Integer(string='MCP Request Size (MB)', config_parameter='om_ai_mcp.max_body_mb',
                                           default=10, help='Largest request an AI app may send to the MCP server.')
    om_ai_mcp_document_kb = fields.Integer(string='MCP Document Text Size (KB)', default=10240,
                                           config_parameter='om_ai_mcp.document_kb',
                                           help='Largest PDF or Office file whose text is read for an AI app; larger '
                                                'files are given as a download link.')
    om_ai_mcp_approval_delete = fields.Boolean(string='Approve MCP Deletions',
                                               config_parameter='om_ai_mcp.approval_delete',
                                               help='Deletions and cancellations asked by AI apps wait until an AI '
                                                    'administrator approves them.')
    om_ai_mcp_approval_batch = fields.Integer(string='Approve MCP Changes Above',
                                              config_parameter='om_ai_mcp.approval_batch',
                                              help='Changes of more records than this in one call wait until an AI '
                                                   'administrator approves them. 0 for never.')

    @api.constrains('om_ai_mcp_allowed_networks')
    def _check_om_ai_mcp_allowed_networks(self):
        for settings in self:
            invalid = parse_networks(settings.om_ai_mcp_allowed_networks)[1]
            if invalid:
                raise ValidationError(self.env._('Not an address or a network: %s', ', '.join(invalid)))
