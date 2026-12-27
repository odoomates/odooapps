from odoo import models


class PosSession(models.Model):
    _inherit = 'pos.session'

    def _create_picking_at_end_of_session(self):
        return super(
            PosSession, self.with_context(om_negative_pos_session_id=self.id))._create_picking_at_end_of_session()
