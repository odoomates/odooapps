from odoo.http import request

from odoo.addons.bus.controllers.main import BusController


class ThemeLiteBusController(BusController):

    def _poll(self, dbname, channels, last, options):
        """Internal users also listen on the internal users group, where
        _om_reload_views() asks open list and kanban views to reload."""
        if request.session.uid and request.env.user._is_internal():
            group = request.env.ref('base.group_user', raise_if_not_found=False)
            if group:
                channels = [*channels, group]
        return super()._poll(dbname, channels, last, options)
