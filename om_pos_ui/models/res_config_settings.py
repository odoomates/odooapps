from odoo import fields, models

OM_UI_SWATCHES = {
    'red': '#b42318',
    'orange': '#c2560c',
    'green': '#15803d',
    'teal': '#0b7a75',
    'blue': '#1d4ed8',
    'violet': '#6a45d8',
    'pink': '#be185d',
    'graphite': '#334155',
}


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_om_ui_style = fields.Selection(related='pos_config_id.om_ui_style', readonly=False)
    pos_om_ui_color_mode = fields.Selection(related='pos_config_id.om_ui_color_mode', readonly=False)
    pos_om_ui_density = fields.Selection(related='pos_config_id.om_ui_density', readonly=False)
    pos_om_ui_category_position = fields.Selection(related='pos_config_id.om_ui_category_position', readonly=False)
    pos_om_ui_card_price = fields.Boolean(related='pos_config_id.om_ui_card_price', readonly=False)
    pos_om_ui_card_stock = fields.Boolean(related='pos_config_id.om_ui_card_stock', readonly=False)
    pos_om_ui_quick_keys = fields.Boolean(related='pos_config_id.om_ui_quick_keys', readonly=False)
    pos_om_ui_cart_controls = fields.Boolean(related='pos_config_id.om_ui_cart_controls', readonly=False)
    pos_om_ui_cash_notes = fields.Boolean(related='pos_config_id.om_ui_cash_notes', readonly=False)
    pos_om_ui_welcome = fields.Boolean(related='pos_config_id.om_ui_welcome', readonly=False)
    pos_om_ui_welcome_title = fields.Char(related='pos_config_id.om_ui_welcome_title', readonly=False)
    pos_om_ui_welcome_subtitle = fields.Char(related='pos_config_id.om_ui_welcome_subtitle', readonly=False)
    pos_om_ui_custom_colors = fields.Boolean(related='pos_config_id.om_ui_custom_colors', readonly=False)
    pos_om_ui_color_accent = fields.Char(related='pos_config_id.om_ui_color_accent', readonly=False)
    pos_om_ui_color_bg = fields.Char(related='pos_config_id.om_ui_color_bg', readonly=False)
    pos_om_ui_color_bar = fields.Char(related='pos_config_id.om_ui_color_bar', readonly=False)

    def action_om_ui_reset_colors(self):
        """Back to the colours of the look: the custom colours are emptied."""
        self.ensure_one()
        self.pos_config_id.write({'om_ui_color_accent': False, 'om_ui_color_bg': False, 'om_ui_color_bar': False})

    def action_om_ui_swatch(self):
        """Main colour from one of the ready swatches (context key om_swatch)."""
        self.ensure_one()
        color = OM_UI_SWATCHES.get(self.env.context.get('om_swatch'))
        if color:
            self.pos_config_id.write({'om_ui_custom_colors': True, 'om_ui_color_accent': color})
