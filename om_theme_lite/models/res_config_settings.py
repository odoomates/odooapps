from odoo import fields, models

from .res_company import THEME_COLOR_FIELDS


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_home_background = fields.Image(related='company_id.om_home_background', readonly=False)
    om_favicon = fields.Image(
        related='company_id.om_favicon', readonly=False, string='Backend Favicon')

    om_color_brand = fields.Char(related='company_id.om_color_brand', readonly=False)
    om_color_primary = fields.Char(related='company_id.om_color_primary', readonly=False)
    om_color_info = fields.Char(related='company_id.om_color_info', readonly=False)
    om_color_success = fields.Char(related='company_id.om_color_success', readonly=False)
    om_color_warning = fields.Char(related='company_id.om_color_warning', readonly=False)
    om_color_danger = fields.Char(related='company_id.om_color_danger', readonly=False)
    om_sidebar_bg = fields.Char(related='company_id.om_sidebar_bg', readonly=False)
    om_sidebar_text = fields.Char(related='company_id.om_sidebar_text', readonly=False)
    om_sidebar_active = fields.Char(related='company_id.om_sidebar_active', readonly=False)

    om_no_quick_create = fields.Boolean(
        string='No quick create',
        config_parameter='om_theme_lite.no_quick_create',
        help="Many2one fields no longer offer to create a record straight from the typed "
             "name. Create and edit stays available.")

    def om_reset_theme_colors(self):
        """Back to the theme's own colours for the current company."""
        self.ensure_one()
        self.company_id.write(dict.fromkeys(THEME_COLOR_FIELDS, False))
        return {'type': 'ir.actions.client', 'tag': 'reload'}
