from odoo import models

from ..parsers.kenya_bank import KenyaReader


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _om_bank_table_readers(self):
        """ The M-Pesa business statements and the statements of the Kenyan banks are read without a file map; the
        short code of the M-Pesa statement, or the account number of the bank statement, finds the journal. """
        return [*super()._om_bank_table_readers(), KenyaReader()]

    def _import_statement(self, statement, filename, attachment):
        """ An M-Pesa statement of an overlapping period: the transactions already imported are left out here, and
        the opening and closing balances of the new statement are those around the transactions left, so that the
        statement stays complete. """
        if statement.get(KenyaReader.statement_key) != 'mpesa' or not statement.get('transactions'):
            return super()._import_statement(statement, filename, attachment)
        journal = self._find_journal(statement, filename)
        transactions = statement['transactions']
        import_ids = {f"{journal.id}-{transaction['unique_import_id']}" for transaction in transactions}
        already_imported = set(self.env['account.bank.statement.line'].sudo().search_fetch(
            [('unique_import_id', 'in', list(import_ids))], ['unique_import_id'],
        ).mapped('unique_import_id'))
        kept = [transaction for transaction in transactions
                if f"{journal.id}-{transaction['unique_import_id']}" not in already_imported]
        skipped = len(transactions) - len(kept)
        if not skipped:
            return super()._import_statement(statement, filename, attachment)
        if not kept:
            return self.env['account.bank.statement'], skipped
        statement = dict(statement, transactions=kept)
        positions = [transactions.index(transaction) for transaction in kept]
        contiguous = positions == list(range(positions[0], positions[0] + len(kept)))
        if contiguous and statement.get('balance_start') is not None \
                and all(transaction.get('om_ke_balance') is not None for transaction in kept):
            statement['balance_start'] = round(kept[0]['om_ke_balance'] - kept[0]['amount'], 2)
            statement['balance_end_real'] = kept[-1]['om_ke_balance']
        else:
            statement.pop('balance_start', None)
            statement.pop('balance_end_real', None)
        created, left_out = super()._import_statement(statement, filename, attachment)
        return created, left_out + skipped
