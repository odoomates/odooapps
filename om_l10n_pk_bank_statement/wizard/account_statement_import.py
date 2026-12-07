from odoo import models

from ..parsers.pakistan_bank import PakistanReader


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _om_bank_table_readers(self):
        """ The statements of the Pakistani banks are read without a file map; their IBAN or account number (the
        last 16 digits of the IBAN, with or without the leading zeros, or masked but for its last digits) finds the
        journal. """
        return [*super()._om_bank_table_readers(), PakistanReader()]
