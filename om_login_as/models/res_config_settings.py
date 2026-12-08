from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_login_as_minutes = fields.Integer(
        string='Login as Time Limit', config_parameter='om_login_as.minutes', default=60,
        help="Minutes after which a login as ends and the administrator is back to themselves.")
