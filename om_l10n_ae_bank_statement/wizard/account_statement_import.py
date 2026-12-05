import logging
import re

from odoo import _, models
from odoo.exceptions import UserError

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

from ..parsers import uae_bank

_logger = logging.getLogger(__name__)


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _parse_file(self, data, filename):
        """ The statements of the UAE banks are read without a file map. A file map chosen in the wizard, or set on
        the journal, still reads the file as before. """
        if not self.map_id:
            try:
                statements = uae_bank.parse(data, filename, {})
            except StatementFileError as error:
                raise UserError(_('The file %(file)s cannot be imported: %(error)s', file=filename, error=error))
            except Exception as error:  # noqa: BLE001 the other formats are still tried
                _logger.info("%s is not the statement of a UAE bank: %s", filename, error)
                statements = None
            if statements:
                return statements
        return super()._parse_file(data, filename)

    def _match_journal(self, statement):
        """ The UAE banks write the IBAN of the account, or its account number (the last 16 digits of the IBAN,
        written with or without the leading zeros), or mask it but for its last digits (XXXXXXXX1234): the
        journal is then the only one whose bank account is that account. """
        journal = super()._match_journal(statement)
        if journal or not statement.get('om_ae_bank'):
            return journal
        Journal = self.env['account.journal']
        number = re.sub(r'[^0-9AEX]', '', (statement.get('account_number') or '').upper())
        # a full IBAN of another journal is another account: the base already matched an equal one
        full_iban = number.startswith('AE') and 'X' not in number
        if number.startswith('AE'):
            # the account part of the IBAN, after the check digits and the code of the bank
            number = number[7:]
        if not number.replace('X', '') or not number.replace('X', '').isdigit():
            return Journal
        journals = Journal.search([
            ('type', 'in', ('bank', 'cash', 'credit')),
            ('company_id', 'in', self.env.companies.ids),
            ('bank_account_id', '!=', False),
        ])

        def digits(journal):
            sanitized = (journal.bank_account_id.sanitized_account_number or '').upper()
            if sanitized.startswith('AE') and len(sanitized) == 23:
                if full_iban:
                    return ''
                sanitized = sanitized[7:]
            return sanitized.lstrip('0') if sanitized.isdigit() else ''

        if 'X' in number:
            suffix = number.rsplit('X', 1)[1]
            if len(suffix) < 4:
                return Journal
            matching = journals.filtered(lambda journal: digits(journal).endswith(suffix))
        else:
            matching = journals.filtered(lambda journal: digits(journal) and digits(journal) == number.lstrip('0'))
        return matching if len(matching) == 1 else Journal
