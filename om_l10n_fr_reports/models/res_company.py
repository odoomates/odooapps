from odoo import fields, models

from .pcg import FRENCH_CHARTS

# the accounts of the French chart of accounts (l10n_fr_account) the settings of a French company start with
FRENCH_ACCOUNTS = {
    # tax closing: the VAT due (TVA à décaisser) and the VAT credit carried forward (crédit de TVA à reporter)
    'om_tax_payable_account_id': 'pcg_44551',
    'om_tax_receivable_account_id': 'pcg_44567',
    # the euro rounding of the VAT due: other operating income and expenses
    'om_tax_rounding_gain_account_id': 'pcg_758',
    'om_tax_rounding_loss_account_id': 'pcg_658',
    # disposals of assets: proceeds and book value of the fixed assets sold (PCG 2025)
    'asset_disposal_proceeds_account_id': 'pcg_757',
    'asset_disposal_cost_account_id': 'pcg_657',
}

# the options turned on with their accounts: {option: (value, accounts it needs)}
FRENCH_OPTIONS = {
    # the VAT return is filed in whole euros
    'om_tax_closing_rounding': (1.0, ('om_tax_rounding_gain_account_id', 'om_tax_rounding_loss_account_id')),
    # the sale price and the book value of a fixed asset sold are booked apart
    'asset_disposal_gross': (True, ('asset_disposal_proceeds_account_id', 'asset_disposal_cost_account_id')),
}


class ResCompany(models.Model):
    _inherit = 'res.company'

    fr_fiscal_closing_enabled = fields.Boolean(
        string='Enable French Tax Closing (CA3)',
        default=False,
        help="Allocate the tax closing according to the French CA3 return.",
    )

    fr_refund_account_id = fields.Many2one('account.account', string='VAT Refund', check_company=True)
    fr_similar_tax_account_id = fields.Many2one('account.account', string='Similar Taxes Payable', check_company=True)
    fr_excise_payable_account_id = fields.Many2one(
        'account.account', string='Energy Excise Payable', check_company=True
    )
    fr_excise_refund_account_id = fields.Many2one('account.account', string='Energy Excise Refund', check_company=True)

    def _om_prefill_values(self):
        values = super()._om_prefill_values()
        if (self.root_id.chart_template or '') not in FRENCH_CHARTS:
            return values
        chart = self.env['account.chart.template'].with_company(self.root_id)
        accounts = {}
        for name, xmlid in FRENCH_ACCOUNTS.items():
            account = chart.ref(xmlid, raise_if_not_found=False)
            if name in self._fields and account:
                accounts[name] = account
        # Prefer existing PCG accounts; never create or replace a configured account.
        for name, codes in {
            'fr_refund_account_id': ('445830', '44583'),
            'fr_similar_tax_account_id': ('445580', '44558'),
        }.items():
            for code in codes:
                account = self._om_prefill_account(code)
                if account:
                    accounts[name] = account
                    break
        values.update(accounts)
        for name, (value, needed) in FRENCH_OPTIONS.items():
            # an option is turned on only with the accounts it books on, set or proposed
            if name in self._fields and all(accounts.get(field) or self[field] for field in needed):
                values[name] = value
        return values
