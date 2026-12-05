import logging
import re

from odoo import _, models
from odoo.exceptions import UserError

from odoo.addons.om_account_bank_statement_import.parsers import StatementFileError

from ..parsers import indian_bank

_logger = logging.getLogger(__name__)


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _parse_file(self, data, filename):
        """ The statements of the Indian banks are read without a file map. A file map chosen in the wizard, or set
        on the journal, still reads the file as before. A table whose bank is not recognised is first offered to the
        other formats, such as the statements of the banks of another country, and read here only when none of
        them takes it. """
        if not self.map_id:
            try:
                statements = indian_bank.parse(data, filename, {})
            except StatementFileError as error:
                raise UserError(_('The file %(file)s cannot be imported: %(error)s', file=filename, error=error))
            except Exception as error:  # noqa: BLE001 the other formats are still tried
                _logger.info("%s is not the statement of an Indian bank: %s", filename, error)
                statements = None
            if statements and all(statement.get('om_in_bank') == 'other' for statement in statements):
                try:
                    return super()._parse_file(data, filename)
                except UserError:
                    return statements
            if statements:
                return statements
        return super()._parse_file(data, filename)

    def _match_journal(self, statement):
        """ The Indian banks write the account number with leading zeros (SBI), or masked but for its last digits
        (XXXXXXXX1234): the journal is then the only one whose bank account has those digits. """
        journal = super()._match_journal(statement)
        if journal or not statement.get('om_in_bank'):
            return journal
        Journal = self.env['account.journal']
        number = re.sub(r'[^0-9X]', '', (statement.get('account_number') or '').upper())
        if not number.replace('X', ''):
            return Journal
        journals = Journal.search([
            ('type', 'in', ('bank', 'cash', 'credit')),
            ('company_id', 'in', self.env.companies.ids),
            ('bank_account_id', '!=', False),
        ])

        def digits(journal):
            sanitized = journal.bank_account_id.sanitized_account_number or ''
            return sanitized if sanitized.isdigit() else ''

        if 'X' in number:
            prefix, suffix = number.split('X', 1)[0], number.rsplit('X', 1)[1]
            if len(suffix) < 4:
                return Journal
            matching = journals.filtered(
                lambda journal: digits(journal).endswith(suffix) and digits(journal).startswith(prefix)
                and len(digits(journal)) >= len(prefix) + len(suffix))
        else:
            matching = journals.filtered(lambda journal: digits(journal)
                                         and digits(journal).lstrip('0') == number.lstrip('0'))
        return matching if len(matching) == 1 else Journal
