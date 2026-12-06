from odoo import models

from ..parsers.uk_bank import UkReader


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _om_bank_table_readers(self):
        """ The CSV statements of the UK banks are read without a file map; their sort code and account number (or
        GB IBAN) find the journal. """
        return [*super()._om_bank_table_readers(), UkReader()]
