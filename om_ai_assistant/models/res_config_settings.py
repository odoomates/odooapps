from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_ai_assistant_keep_days = fields.Integer(
        string='Keep AI Conversations (days)', config_parameter='om_ai_assistant.keep_days', default=90,
        help='Conversations of the AI Assistant panel are removed this many days after their last message. '
             '0 to keep them until their user deletes them.')
