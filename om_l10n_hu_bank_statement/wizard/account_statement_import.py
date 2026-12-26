from odoo import models

from ..parsers import hungarian_bank


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _get_parsers(self):
        """The files of the Hungarian banks are tried before the CSV files read with a file map."""
        parsers = super()._get_parsers()
        position = next((index for index, parser in enumerate(parsers) if parser.__module__.endswith('.csv_file')),
                        len(parsers))
        return [*parsers[:position], hungarian_bank.parse, *parsers[position:]]

    def _match_journal(self, statement):
        """The journal of a Hungarian account number, written with 16 or 24 digits or as an IBAN."""
        account = statement.get('hu_account')
        if not account:
            return super()._match_journal(statement)
        journals = self.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash', 'credit')), ('company_id', 'in', self.env.companies.ids),
            ('bank_account_id', '!=', False),
        ])
        return journals.filtered(lambda journal: hungarian_bank.account_digits(
            journal.bank_account_id.sanitized_account_number) == account)[:1]
