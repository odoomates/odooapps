from odoo import models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    def _get_check_format(self):
        """ An Indian bank journal without a cheque format takes the format of its bank, found by the bank code
        (first 4 letters) of the IFSC of its account, else of its BIC """
        self.ensure_one()
        if not self.check_format_id and self.company_id.account_fiscal_country_id.code == 'IN':
            account = self.bank_account_id
            prefix = (account.clearing_number or account.bank_bic or '').strip().upper()[:4]
            if len(prefix) == 4:
                check_format = self.env['account.check.format'].search([
                    ('om_in_ifsc_prefix', '=ilike', prefix),
                    '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
                ], limit=1)
                if check_format:
                    return check_format
        return super()._get_check_format()
