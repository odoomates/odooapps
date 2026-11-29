from odoo import models
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def color_scheme(self):
        """ The colour scheme of the user: light, dark, or that of the device, which the browser keeps
        in the color_scheme cookie (set by the theme when it differs from what was served). """
        scheme = super().color_scheme()
        user = self.env.user
        if not user or user._is_public():
            return scheme
        choice = user.om_pro_color_scheme or 'light'
        if choice == 'system':
            return 'dark' if request and request.httprequest.cookies.get('color_scheme') == 'dark' else 'light'
        return choice

    def session_info(self):
        """ Tell the browser which apps the user pinned at the top of the sidebar, and the colour scheme
        the user chose. """
        info = super().session_info()
        user = self.env.user
        if user and not user._is_public():
            pinned = user.om_pro_pinned_apps
            info['om_pro_pinned_apps'] = pinned if isinstance(pinned, list) else []
            info['om_pro_color_scheme'] = user.om_pro_color_scheme or 'light'
        return info
