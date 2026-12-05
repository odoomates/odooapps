from odoo import api, fields, models

from .check_format import CROSSINGS
from .indian_numbers import group_indian

CHEQUE_STATUSES = [
    ('draft', 'Not Printed'),
    ('issued', 'Issued'),
    ('cleared', 'Cleared'),
    ('stale', 'Stale (over 3 months)'),
    ('void', 'Void'),
]


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    om_in_crossing = fields.Selection(
        CROSSINGS, string='Crossing', copy=False,
        help="The crossing printed on the cheque. Leave it empty for the default crossing of the cheque format.")
    om_in_bearer = fields.Selection(
        [('strike', 'Order Cheque (strike "or Bearer")'), ('keep', 'Bearer Cheque')],
        string='Order / Bearer', copy=False,
        help="Whether the words OR BEARER of the cheque are struck through. Leave it empty for the default of the "
             "cheque format.")
    om_in_valid_until = fields.Date(
        string='Valid Until', compute='_compute_om_in_cheque_status',
        help="The last day to present the cheque: 3 months from its date.")
    om_in_cheque_status = fields.Selection(
        CHEQUE_STATUSES, string='Cheque Status', compute='_compute_om_in_cheque_status')
    om_in_positive_pay_date = fields.Date(
        string='Sent to Positive Pay', copy=False, readonly=True,
        help="When the cheque was last written to a Positive Pay file for the bank.")

    @api.depends('date', 'state', 'is_matched', 'is_sent', 'check_number')
    def _compute_om_in_cheque_status(self):
        today = fields.Date.context_today(self)
        valid_until = self.env['account.check.format']._om_in_valid_until
        for payment in self:
            payment.om_in_valid_until = valid_until(payment.date)
            if payment.state in ('canceled', 'rejected'):
                status = 'void'
            elif payment.state == 'draft' or not payment.check_number:
                status = 'draft'
            elif payment.is_matched:
                status = 'cleared'
            elif payment.om_in_valid_until and payment.om_in_valid_until < today:
                status = 'stale'
            elif payment.is_sent:
                status = 'issued'
            else:
                status = 'draft'
            payment.om_in_cheque_status = status

    def _om_check_pages(self, check_format):
        pages = super()._om_check_pages(check_format)
        for index, page in enumerate(pages):
            values = page['values']
            if index == 0:
                if self.om_in_crossing:
                    values['om_crossing'] = check_format._om_in_crossing_text(self.om_in_crossing)
                if self.om_in_bearer:
                    values['om_bearer'] = self.om_in_bearer == 'strike'
            page['om_validity'] = check_format._om_in_validity_text(self.date)
        return pages

    def _om_in_register_amount(self):
        """ :return: the amount for the cheque register, grouped the Indian way """
        self.ensure_one()
        text = group_indian(self.amount, self.currency_id.decimal_places)
        return text if self.currency_id.name == 'INR' else '%s %s' % (self.currency_id.name, text)

    @api.model
    def _om_in_register_amount_total(self, payments):
        """ :return: the total of the cheques for the cheque register, per currency """
        totals = []
        for currency in payments.currency_id.sorted(lambda currency: currency.name != 'INR'):
            total = sum(payments.filtered(lambda payment: payment.currency_id == currency).mapped('amount'))
            text = group_indian(total, currency.decimal_places)
            totals.append(text if currency.name == 'INR' else '%s %s' % (currency.name, text))
        return ' + '.join(totals) or '0.00'
