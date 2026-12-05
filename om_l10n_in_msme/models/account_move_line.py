from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    om_msme_interest_bill_id = fields.Many2one(
        'account.move', string="MSME Interest For", index='btree_not_null', readonly=True,
        help="Vendor bill whose late payment this interest (section 16 of the MSMED Act) is for.")
