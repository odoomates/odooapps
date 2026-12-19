from odoo import fields, models


class OmQueueToken(models.Model):
    _inherit = 'om.queue.token'

    booking_id = fields.Many2one(
        'om.appointment.booking', readonly=True, index='btree_not_null', ondelete='set null')

    def _set_state(self, state, check=True, **values):
        result = super()._set_state(state, check=check, **values)
        if state == 'done':
            # served at the counter: the appointment took place
            self.booking_id.sudo().action_done()
        return result
