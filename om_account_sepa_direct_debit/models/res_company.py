from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .. import sepa_dd


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_sdd_creditor_identifier = fields.Char(
        string='SEPA Creditor Identifier',
        help="The identifier your bank or the national authority gave you to collect SEPA direct debits (ICS in "
             "France, Gläubiger-ID in Germany), e.g. FR12ZZZ123456.")
    om_sdd_prenotification_email = fields.Boolean(
        string='Send Pre-notifications by Email', default=True,
        help="Tell the customer by email the amount and the date of each collection before it is sent to the bank. "
             "Turn it off when the customer is told another way, e.g. on the invoice or in the contract.")
    om_sdd_invoice_note = fields.Boolean(
        string='Direct Debit Line on Invoices', default=False,
        help="Print on the open customer invoices of customers with an active mandate that the invoice will be "
             "collected by SEPA direct debit, with the mandate and the debited account.")
    om_sdd_prenotification_days = fields.Integer(
        string='Pre-notification Days', default=14,
        help="How many calendar days before the collection date the customer must be told: 14 by the rulebook "
             "unless a shorter period is agreed with the customer (set on the mandate).")

    @api.constrains('om_sdd_creditor_identifier')
    def _check_om_sdd_creditor_identifier(self):
        for company in self:
            value = company.om_sdd_creditor_identifier
            if value and not sepa_dd.is_valid_creditor_identifier(value):
                raise ValidationError(self.env._('%s is not a valid SEPA creditor identifier.', value))

    @api.constrains('om_sdd_prenotification_days')
    def _check_om_sdd_prenotification_days(self):
        if any(company.om_sdd_prenotification_days < 0 for company in self):
            raise ValidationError(self.env._('The pre-notification days cannot be negative.'))
