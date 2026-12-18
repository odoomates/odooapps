from datetime import timedelta

from odoo import fields, models
from odoo.tools import consteq

MAX_ATTEMPTS = 5
LOCK_MINUTES = 5


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    om_pin_failures = fields.Integer(
        string="Wrong PINs on the Shop Floor", groups='hr.group_hr_user', readonly=True, copy=False)
    om_pin_locked_until = fields.Datetime(
        string="Shop Floor PIN Locked Until", groups='hr.group_hr_user', readonly=True, copy=False)

    def _om_is_pin_locked(self):
        self.ensure_one()
        return bool(self.om_pin_locked_until and self.om_pin_locked_until > fields.Datetime.now())

    def _om_check_pin(self, pin):
        """ Compare the PIN typed on a tablet (as sudo). After some wrong ones the PIN rests for some
        minutes, so that it cannot be guessed by trying them all. """
        self.ensure_one()
        if not self.pin or self._om_is_pin_locked():
            return False
        if consteq(self.pin, str(pin or '')):
            if self.om_pin_failures or self.om_pin_locked_until:
                self.write({'om_pin_failures': 0, 'om_pin_locked_until': False})
            return True
        failures = self.om_pin_failures + 1
        locked = failures >= MAX_ATTEMPTS
        self.write({
            'om_pin_failures': 0 if locked else failures,
            'om_pin_locked_until': fields.Datetime.now() + timedelta(minutes=LOCK_MINUTES) if locked else False,
        })
        return False
