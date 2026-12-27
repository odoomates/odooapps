from odoo import api, fields, models

from ..sepa import PAIN_03, PAIN_09


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    om_sepa_enabled = fields.Boolean(string='SEPA Credit Transfer Enabled', compute='_compute_om_sepa_enabled')
    om_sepa_pain_version = fields.Selection(
        [(PAIN_03, 'pain.001.001.03 (most banks)'), (PAIN_09, 'pain.001.001.09')],
        string='SEPA File Version', required=True, default=PAIN_03,
        help="The version of the ISO 20022 credit transfer file your bank accepts.")
    om_sepa_batch_booking = fields.Boolean(
        string='Batch Booking', default=True,
        help="The bank books one debit for the whole file instead of one per transfer.")
    om_sepa_initiating_name = fields.Char(
        string='Initiating Party Name', help="The name of the sender of the file; the company name when empty.")
    om_sepa_initiating_id = fields.Char(
        string='Initiating Party Identifier',
        help="The identifier your bank gave you for its files, e.g. a SIRET or an issuer number; leave empty "
             "when the bank needs none.")
    om_sepa_initiating_issuer = fields.Char(
        string='Identifier Issuer', help="Who issued the identifier, when your bank asks for it.")
    om_sepa_date_per_payment = fields.Boolean(
        string='Execution Date per Payment',
        help="One execution date per payment date in the file; otherwise all transfers of a batch are executed "
             "on the date of the batch.")

    @api.depends('outbound_payment_method_line_ids.code')
    def _compute_om_sepa_enabled(self):
        for journal in self:
            journal.om_sepa_enabled = 'sepa_ct' in journal.outbound_payment_method_line_ids.mapped('code')
