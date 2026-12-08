import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
THEME_COLOR_FIELDS = (
    'om_color_brand', 'om_color_primary', 'om_color_info', 'om_color_success',
    'om_color_warning', 'om_color_danger', 'om_sidebar_bg', 'om_sidebar_text',
    'om_sidebar_active',
)


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_home_background = fields.Image(
        string='Home screen background',
        max_width=2560,
        max_height=1600,
        help="Shown behind the app launcher and on the login page.",
    )
    om_favicon = fields.Image(
        string='Favicon',
        max_width=256,
        max_height=256,
        help="The small icon in the browser tab.",
    )
    om_uses_default_logo = fields.Boolean(
        compute='_compute_om_uses_default_logo',
        help="The company still has the logo Odoo ships, so the login page shows none.",
    )

    @api.depends('logo')
    def _compute_om_uses_default_logo(self):
        default_logo = self._get_logo()
        for company in self:
            company.om_uses_default_logo = not company.logo or company.logo == default_logo

    # Theme colours. Empty means the theme's own colour, so a company that never
    # sets one sees the theme exactly as it ships.
    om_color_brand = fields.Char(
        string='Brand colour',
        help="Main buttons, the selected row and highlights. Empty: the theme's plum.")
    om_color_primary = fields.Char(
        string='Primary colour',
        help="Links, actions, focus lines and switches. Empty: the theme's teal.")
    om_color_info = fields.Char(string='Info colour')
    om_color_success = fields.Char(string='Success colour')
    om_color_warning = fields.Char(string='Warning colour')
    om_color_danger = fields.Char(string='Danger colour')
    om_sidebar_bg = fields.Char(string='Sidebar background')
    om_sidebar_text = fields.Char(string='Sidebar text')
    om_sidebar_active = fields.Char(string='Sidebar active app')

    @api.constrains(*THEME_COLOR_FIELDS)
    def _check_om_theme_colors(self):
        for company in self:
            for name in THEME_COLOR_FIELDS:
                value = company[name]
                if value and not COLOR_RE.match(value):
                    raise ValidationError(_(
                        "%(field)s: \"%(value)s\" is not a colour. Use the colour picker or "
                        "a value such as #714b67.",
                        field=company._fields[name].string, value=value))

    def _om_theme_colors(self):
        """ :return: {key: '#rrggbb'} of the theme colours this company has set. Only
        well-formed values are returned: they end up in a style sheet. """
        self.ensure_one()
        colors = {}
        for name in THEME_COLOR_FIELDS:
            value = self[name]
            if value and COLOR_RE.match(value):
                colors[name[len('om_'):]] = value.lower()
        return colors
