from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    asset_category_id = fields.Many2one(
        'account.asset.category', string='Asset Category', company_dependent=True,
        domain="[('type', '=', 'purchase')]",
        help="Category of the assets created by the vendor bill lines booked on this account, when they are "
             "posted. A category given by the product of the line comes first.")
    asset_creation = fields.Selection(
        [('draft', 'Draft'), ('validate', 'Running')], string='Create Assets', company_dependent=True, default='validate',
        help="Draft: the assets are created to be checked and confirmed. Running: they are confirmed at once and "
             "depreciate from their date.")
    asset_split = fields.Selection(
        [('line', 'One asset for the line'), ('unit', 'One asset per unit')], string='Assets per Line', default='line',
        company_dependent=True,
        help="One asset for the whole quantity of a bill line, or one asset for each unit of it.")

    def _get_asset_setup(self):
        """ :return: (category, confirm, per unit) of the assets of the bill lines booked on the account """
        self.ensure_one()
        return self.asset_category_id, (self.asset_creation or 'validate') == 'validate', self.asset_split == 'unit'
