import re

from odoo import models


class ResPartnerBank(models.Model):
    _inherit = 'res.partner.bank'

    def _om_uk_sort_code_account(self):
        """ :return: (sort code, account number) of a UK bank account, 6 and 8 digits, or (False, False).

        Read from a GB IBAN (GBkk BANK SSSSSS AAAAAAAA), else from the sort code (the clearing number of the
        account, labelled "Sort Code" in Odoo) and the account number. A 7-digit account number is completed
        with a leading zero, as UK banks do. """
        self.ensure_one()
        number = (self.sanitized_account_number or '').upper()
        if number.startswith('GB') and len(number) == 22 and number[8:].isdigit():
            return number[8:14], number[14:22]
        sort_code = re.sub(r'\D', '', self.clearing_number or '')
        if len(number) == 7 and number.isdigit():
            number = '0' + number
        if len(sort_code) == 6 and len(number) == 8 and number.isdigit():
            return sort_code, number
        return False, False
