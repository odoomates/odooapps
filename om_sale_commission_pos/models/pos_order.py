from odoo import models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _om_commission_salesperson(self):
        """The salesperson earning the commission of the order: when the shop logs in with employees, the user
        of the employee on the order (no salesperson when the employee has no user), else the user of the order.
        """
        self.ensure_one()
        if 'employee_id' in self._fields and self.employee_id:
            return self.employee_id.user_id
        return self.user_id
