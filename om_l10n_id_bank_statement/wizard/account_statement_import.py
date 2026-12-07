from odoo import models

from ..parsers.indonesian_bank import IndonesianReader


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _om_bank_table_readers(self):
        """ The statements of the Indonesian banks are read without a file map; their account number (with or
        without the leading zeros, or masked but for its last digits) finds the journal. """
        return [*super()._om_bank_table_readers(), IndonesianReader()]
