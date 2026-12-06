from odoo import fields, models, _
from odoo.exceptions import UserError

UK_BANK_VALUES = {'om_uk_sort_code', 'om_uk_account_number'}


class AccountBatchPaymentLayout(models.Model):
    _inherit = 'account.batch.payment.layout'

    def _payment_values(self, payment, line_number):
        values = super()._payment_values(payment, line_number)
        sort_code, account = payment.partner_bank_id._om_uk_sort_code_account() if payment.partner_bank_id \
            else (False, False)
        values.update({'om_uk_sort_code': sort_code or '', 'om_uk_account_number': account or ''})
        return values

    def _check_payments(self, payments):
        super()._check_payments(payments)
        if UK_BANK_VALUES.intersection(self.line_ids.mapped('value')):
            missing = payments.filtered(
                lambda payment: not payment.partner_bank_id
                or not payment.partner_bank_id._om_uk_sort_code_account()[0])
            if missing:
                raise UserError(_(
                    'The bank file needs the sort code and the 8-digit account number of the partner, missing on: '
                    '%s', ', '.join(missing.mapped('display_name'))))


class AccountBatchPaymentLayoutLine(models.Model):
    _inherit = 'account.batch.payment.layout.line'

    value = fields.Selection(
        selection_add=[('om_uk_sort_code', 'Sort Code (UK)'), ('om_uk_account_number', 'Account Number (UK, 8 digits)')],
        ondelete={'om_uk_sort_code': 'set default', 'om_uk_account_number': 'set default'})
