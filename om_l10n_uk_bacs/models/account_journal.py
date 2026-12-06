from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    om_bacs_enabled = fields.Boolean(string='Bacs Enabled', compute='_compute_om_bacs_enabled')
    om_bacs_sun = fields.Char(
        string='Service User Number', size=6, copy=False,
        help="The 6-digit Bacs Service User Number (SUN) your bank gave the company for its payment files.")
    om_bacs_work = fields.Selection(
        [('daily', 'Bacs Direct Credit (3-day cycle)'), ('fps', 'Faster Payments (same day)')],
        string='Bacs File Type', default='daily', required=True,
        help="Bacs: the file is processed on the processing day of the batch and the money arrives the next "
             "working day. Faster Payments: the file is processed the day it is made.")
    om_bacs_user_name = fields.Char(
        string='Account Name in Bacs Files',
        help="The name of the bank account of the company as your bank knows it (18 characters are sent); the "
             "company name when empty.")

    def _default_outbound_payment_methods(self):
        res = super()._default_outbound_payment_methods()
        if self._is_payment_method_available('om_bacs_ct'):
            res |= self.env.ref('om_l10n_uk_bacs.account_payment_method_bacs_ct')
        return res

    @api.depends('outbound_payment_method_line_ids.code')
    def _compute_om_bacs_enabled(self):
        for journal in self:
            journal.om_bacs_enabled = 'om_bacs_ct' in journal.outbound_payment_method_line_ids.mapped('code')

    @api.constrains('om_bacs_sun')
    def _check_om_bacs_sun(self):
        for journal in self:
            if journal.om_bacs_sun and not (len(journal.om_bacs_sun) == 6 and journal.om_bacs_sun.isdigit()):
                raise ValidationError(_('The Service User Number of %s has 6 digits.', journal.display_name))
