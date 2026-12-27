from odoo import api, fields, models
from odoo.exceptions import AccessError


class OmQueueToken(models.Model):
    _inherit = 'om.queue.token'

    booking_id = fields.Many2one(
        'om.appointment.booking', readonly=True, index='btree_not_null', ondelete='set null')

    def _check_booking_vals(self, vals):
        """The check-in links the token: serving it closes the appointment."""
        if not self.env.su and 'booking_id' in vals:
            raise AccessError(self.env._("The booking of a token is set by the check-in."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                if vals.get('booking_id'):
                    self._check_booking_vals(vals)
            # no default value either
            vals_list = [{**vals, 'booking_id': False} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        self._check_booking_vals(vals)
        return super().write(vals)

    def _set_state(self, state, check=True, **values):
        result = super()._set_state(state, check=check, **values)
        if state == 'done':
            # served at the counter: the appointment took place
            self.booking_id.sudo().action_done()
        return result
