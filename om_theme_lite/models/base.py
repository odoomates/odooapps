from odoo import models

RELOAD_VIEWS = 'om_theme_lite/reload_views'


class Base(models.AbstractModel):
    _inherit = 'base'

    def _om_reload_views(self):
        """Ask the list and kanban views of this model that are open in the browsers of
        internal users to reload.

        Meant for automated and server actions ("Execute Code"), e.g.
        ``records._om_reload_views()`` or ``model._om_reload_views()``. The message is
        sent when the transaction commits, and a view that is being edited or has
        records selected skips it rather than lose the user's work.
        """
        group = self.env.ref('base.group_user', raise_if_not_found=False)
        if group:
            self.env['bus.bus']._sendone(group, RELOAD_VIEWS, {'model': self._name})
        return True
