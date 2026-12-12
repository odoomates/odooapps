from odoo import models

from ..parsers.qatar_bank import QatarReader


class AccountStatementImport(models.TransientModel):
    _inherit = 'account.statement.import'

    def _om_bank_table_readers(self):
        """ The statements of the Qatari banks are read without a file map; their IBAN or account number, also
        masked, finds the journal. """
        return [*super()._om_bank_table_readers(), QatarReader()]
