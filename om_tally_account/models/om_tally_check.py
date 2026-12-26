from odoo import fields, models


class OmTallyCheckLine(models.Model):
    """ One account of the trial balance check: Tally's balance next to what the import posts. """
    _name = 'om.tally.check.line'
    _description = 'Tally Trial Balance Check'
    _inherit = 'om.account.connector.check.mixin'

    _connector_balance_field = 'tally_balance'

    import_id = fields.Many2one('om.tally.import', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='import_id.currency_id')
    ledger_names = fields.Char(string='Tally Ledgers')
    tally_balance = fields.Monetary(string='Tally')
