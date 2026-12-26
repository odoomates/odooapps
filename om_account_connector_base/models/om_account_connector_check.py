from odoo import api, fields, models


class OmAccountConnectorCheckMixin(models.AbstractModel):
    """ One account of the trial balance check: the balance of the source next to what the import posts. The model of
    the source adds import_id, relates currency_id to it, and adds the monetary field named below. """
    _name = 'om.account.connector.check.mixin'
    _description = 'Accounting Connector Trial Balance Check'
    _order = 'is_explained, abs_difference desc, label'

    _connector_balance_field = 'source_balance'

    currency_id = fields.Many2one('res.currency')
    account_id = fields.Many2one('account.account', string='Odoo Account', ondelete='set null')
    label = fields.Char(string='Account')
    posted_balance = fields.Monetary(string='Odoo after Import')
    existing_balance = fields.Monetary(string='Already in Odoo',
                                       help="What Odoo holds on this account before the cut-over date, outside this "
                                            "import: not zero means the account was already used.")
    difference = fields.Monetary(compute='_compute_difference', store=True)
    abs_difference = fields.Monetary(compute='_compute_difference', store=True)
    note = fields.Char()
    is_explained = fields.Boolean(string='Explained', help="A difference that comes from an option you chose.")

    @api.depends(lambda self: [name for name in (self._connector_balance_field, 'posted_balance')
                               if name in self._fields])
    def _compute_difference(self):
        for line in self:
            difference = line[self._connector_balance_field] - line.posted_balance
            line.difference = line.currency_id.round(difference) if line.currency_id else difference
            line.abs_difference = abs(line.difference)
