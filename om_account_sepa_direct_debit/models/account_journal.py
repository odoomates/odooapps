from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .. import sepa_dd


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    om_sdd_enabled = fields.Boolean(string='SEPA Direct Debit Enabled', compute='_compute_om_sdd_enabled')
    om_sdd_creditor_identifier = fields.Char(
        string='Creditor Identifier',
        help="The SEPA creditor identifier used for the collections of this bank; the one of the company when "
             "empty.")
    om_sdd_pain_version = fields.Selection(
        [(sepa_dd.PAIN_008_02, 'pain.008.001.02 (most banks)'), (sepa_dd.PAIN_008_08, 'pain.008.001.08')],
        string='Direct Debit File Version', required=True, default=sepa_dd.PAIN_008_02,
        help="The version of the ISO 20022 direct debit file your bank accepts.")
    om_sdd_batch_booking = fields.Boolean(
        string='Collection Batch Booking', default=True,
        help="The bank books one credit for each group of collections instead of one per collection.")
    om_sdd_use_frst = fields.Boolean(
        string='First Collections as FRST',
        help="Send the first collection of a recurrent mandate with the sequence type FRST. The rulebook no "
             "longer requires it (a first collection may be RCUR); tick it only when your bank still asks for it.")

    @api.depends('inbound_payment_method_line_ids.code')
    def _compute_om_sdd_enabled(self):
        for journal in self:
            journal.om_sdd_enabled = 'sepa_dd' in journal.inbound_payment_method_line_ids.mapped('code')

    @api.constrains('om_sdd_creditor_identifier')
    def _check_om_sdd_creditor_identifier(self):
        for journal in self:
            value = journal.om_sdd_creditor_identifier
            if value and not sepa_dd.is_valid_creditor_identifier(value):
                raise ValidationError(self.env._('%s is not a valid SEPA creditor identifier.', value))

    def _om_sdd_creditor_identifier(self):
        self.ensure_one()
        return sepa_dd.normalize_creditor_identifier(
            self.om_sdd_creditor_identifier or self.company_id.om_sdd_creditor_identifier)
