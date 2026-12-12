from odoo import fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_tax_closing_date = fields.Date(
        string='Tax Closing Period End', readonly=True, copy=False, index='btree_not_null',
        help="Set on the entry of a tax closing: the last day of the period it closes.")

    def _om_locked_tax_closings(self):
        """ The tax closing entries of a period the tax lock date covers """
        return self.filtered(lambda move: move.om_tax_closing_date and (lock := move.company_id.with_context(
            ignore_exceptions=True).user_tax_lock_date) and move.om_tax_closing_date <= lock)

    def _om_check_locked_tax_closings(self):
        locked = self._om_locked_tax_closings()
        if locked:
            raise UserError(self.env._(
                'The tax closing entry %s is in a locked tax period: move the tax lock date back to change it.',
                locked[0].display_name))

    def unlink(self):
        self._om_check_locked_tax_closings()
        return super().unlink()

    def button_cancel(self):
        self._om_check_locked_tax_closings()
        return super().button_cancel()

    def button_draft(self):
        self.filtered(lambda move: move.state == 'posted')._om_check_locked_tax_closings()
        return super().button_draft()
