from odoo import models


class IrWebsocket(models.AbstractModel):
    _inherit = 'ir.websocket'

    def _build_bus_channel_list(self, channels):
        """Internal users also listen on the internal users group, where
        _om_reload_views() asks open list and kanban views to reload."""
        channels = super()._build_bus_channel_list(channels)
        if self.env.uid and self.env.user._is_internal():
            group = self.env.ref('base.group_user', raise_if_not_found=False)
            if group:
                channels = [*channels, group]
        return channels
