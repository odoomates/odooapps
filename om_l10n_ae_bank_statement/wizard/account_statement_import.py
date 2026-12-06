from odoo import models

from ..parsers.uae_bank import UaeReader


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _om_bank_table_readers(self):
        """ The statements of the UAE banks are read without a file map; their IBAN or account number, also masked,
        finds the journal. """
        return [*super()._om_bank_table_readers(), UaeReader()]
