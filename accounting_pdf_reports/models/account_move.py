from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_tax_closing_date = fields.Date(
        string='Tax Closing Period End', readonly=True, copy=False, index='btree_not_null',
        help="Set on the entry of a tax closing: the last day of the period it closes.")
