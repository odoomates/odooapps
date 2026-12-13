from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    om_pro_pinned_apps = fields.Json(
        string='Pinned apps',
        # the user's own choice, set from the sidebar without write access on res.users
        user_writeable=True,
        help="Apps pinned at the top of the sidebar, by the xmlid of their menu.",
    )

    om_pro_color_scheme = fields.Selection(
        [('light', 'Light'), ('dark', 'Dark'), ('system', 'Same as my device')],
        string='Colour scheme',
        default='light',
        required=True,
        user_writeable=True,
        help="Light or dark backend, or the scheme set on the device the user works on.",
    )
