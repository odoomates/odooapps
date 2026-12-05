from odoo import _, api, models
from odoo.exceptions import UserError
from odoo.tools import format_amount
from odoo.tools.sql import escape_like_value
from odoo.addons.base.models.res_partner_bank import sanitize_account_number

from ..parsers import cfonb


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _get_parsers(self):
        """ CFONB 120 is tried before the CSV files, which take any text file read with a map. """
        parsers = super()._get_parsers()
        csv_parsers = [index for index, parser in enumerate(parsers) if parser.__module__.endswith('.csv_file')]
        parsers.insert(csv_parsers[0] if csv_parsers else len(parsers), cfonb.parse)
        return parsers

    def _match_journal(self, statement):
        """ A CFONB statement gives the bank code, the branch code and the number of its account (``rib``): the
        journal is the one whose bank account is that RIB, with or without its key, or an IBAN holding it. """
        if not statement.get('rib'):
            return super()._match_journal(statement)
        rib = sanitize_account_number(statement['rib'])
        journals = self.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash', 'credit')),
            ('company_id', 'in', self.env.companies.ids),
            ('bank_account_id.sanitized_account_number', 'like', '%' + escape_like_value(rib) + '%'),
        ])
        return journals.filtered(
            lambda journal: self._rib_of_account_number(journal.bank_account_id.sanitized_account_number) == rib)[:1]

    def _find_journal(self, statement, filename):
        """ A file of several accounts needs a journal for each of them; the file of one account may go to the
        journal chosen in the wizard, as for the other formats. """
        if not statement.get('rib') or self._match_journal(statement):
            return super()._find_journal(statement, filename)
        account = statement.get('display_account') or statement['rib']
        if not self.journal_id:
            raise UserError(_(
                'No journal was found for the account %(account)s of the CFONB file %(file)s. Write its IBAN or its '
                'RIB on the bank account of its journal, or choose the journal.',
                account=account, file=filename,
            ))
        if (statement.get('accounts_in_file') or 1) > 1:
            raise UserError(_(
                'The CFONB file %(file)s holds the statements of several accounts, and the account %(account)s is '
                'the bank account of no journal. Write its IBAN or its RIB on the bank account of its journal, then '
                'import the file again.',
                file=filename, account=account,
            ))
        return super()._find_journal(dict(statement, account_number=None), filename)

    def _import_statement(self, statement, filename, attachment):
        """ A CFONB statement whose old balance plus its movements do not give its new balance is refused. """
        if statement.get('rib'):
            self._check_balance(statement, self._find_journal(statement, filename), filename)
        return super()._import_statement(statement, filename, attachment)

    def _check_balance(self, statement, journal, filename):
        currency = journal.currency_id or journal.company_id.currency_id
        start, end = statement.get('balance_start') or 0.0, statement.get('balance_end_real') or 0.0
        movements = sum(transaction['amount'] for transaction in statement.get('transactions') or [])
        if currency.compare_amounts(start + movements, end):
            raise UserError(_(
                'The statement %(statement)s of the file %(file)s does not balance: the old balance %(start)s plus '
                'the movements %(movements)s gives %(computed)s, not the new balance %(end)s. The file may be '
                'incomplete: ask your bank for it again.',
                statement=statement.get('name') or filename, file=filename,
                start=format_amount(self.env, start, currency), movements=format_amount(self.env, movements, currency),
                computed=format_amount(self.env, start + movements, currency),
                end=format_amount(self.env, end, currency),
            ))

    @api.model
    def _rib_of_account_number(self, sanitized):
        """ :return: the bank code, branch code and account number of a RIB (with or without its key), or of an IBAN
        of the French banking system (France, its overseas territories and Monaco) """
        sanitized = sanitized or ''
        if len(sanitized) == 27 and sanitized[:2] in ('FR', 'MC'):
            return sanitized[4:25]
        if len(sanitized) in (21, 23):
            return sanitized[:21]
        return ''
