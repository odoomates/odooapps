"""Where the accounts of the UAE chart of accounts of Odoo (l10n_ae, chart 'ae') go in the IFRS statements: by the
template id of the account (the part of its xml id after the company), then by the template id of its parent account
(the heads of the chart), and last by its type. The lines of the statements are those of the GCC layout."""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import template_rules
from odoo.addons.om_l10n_gcc.models.ifrs_gcc import GccLayout

_lt = LazyTranslate(__name__)


class UaeLayout(GccLayout):
    key = 'uae'
    CHARTS = ('ae',)
    COUNTRIES = ('ae',)
    CATEGORY_LABELS = {
        **GccLayout.CATEGORY_LABELS,
        'income_tax': _lt("Income tax expense (corporate tax)"),
    }
    TEMPLATE_RULES = {
        **template_rules(
            'uae_account_',
            intangibles='100000 100100 100200',
            ppe='110000 110100 110200 110300 110400 110500 110600 110700 110800 110900 111000 111100 111200 111300 '
                '111600',
            rou_assets='111400 111500',
            inventories='120000 120100 120200 120300 120301 120302 120303 120304 120400',
            prepayments='130000 130100 130101 130102 130103 130104 130200 130300 130400 130500 130600 130700 '
                        '130800 130900 131000 131100 131200 131300 131400 131500',
            c_financial='140000 140100 140200 140300 140400',
            trade_receivables='150000 150100 150200 150300',
            other_receivables='150400 151000 151100 151101 151102 151200',
            cash='160000 160100 160101 160102 160600',
            c_borrowings='160200',
            nc_borrowings='200000 200100 200101',
            other_payables='210000 210100 210101 210102 210103 210104 210200 210300 210400 210500 210600 210700 '
                           '210800 220100 220101 220103 220104 220200 220201 230000 230101 230102 230200 240000',
            eosb='220102',
            trade_payables='220000 230100',
            contract_liabilities='240100 240200',
            cost_of_sales='400000 400100 400200 400400 400500 400600 400700 400800',
            employee='410000 410100 410200 410300 410400 410500 410600 410700 410800 411000 411100 411200 411300 '
                     '411400 411500 411600 411700 411900',
            other_expenses='420000 420100 420200 420300 420400 420500 420600 420700 420800 420900 421000 421100 '
                           '421200 421300 421400 421500 421600 421700 421800 421900 422000 422100 422200 422300 '
                           '422400 422500 422600 422700 422800 422900 423000 423100 423200 423300 423310 423320 '
                           '423400 423500 423510 423520 423530 423540 423600 423700 423800 424900 430100 430200 '
                           '430400 430500 430600 430700 430800 440000 440200 440400 440500 440600 440700 440800 '
                           '441000 441100 441200 441300',
            depreciation='423900 424000 424100 424200 424300 424400 424500 424600 424700 424800',
            finance_costs='430000 430300',
            impairment='440100 440300',
            income_tax='440900',
            revenue='500000 500100 500200 500300 500400 500500 500600 500700',
            other_income='510000 510100 510200 510300 510400 510500 510600',
            finance_income='520000 520100 520200',
            share_capital='601000',
            other_reserves='600000 602000',
            statutory_reserve='603000',
            retained_earnings='604000',
            dividends='605000',
        ),
        **GccLayout.TEMPLATE_RULES,
        # the payment providers: on the side of their balance
        'uae_account_160300': ('other_receivables', 'other_payables'),
        'uae_account_160400': ('other_receivables', 'other_payables'),
        'uae_account_160500': ('other_receivables', 'other_payables'),
    }
    # the function of the expenses of the chart that are not administrative
    FUNCTION_TEMPLATES = {
        'uae_account_410500': 'distribution',  # sales commission
        'uae_account_420500': 'distribution',  # warehouse rent
        'uae_account_423700': 'distribution',  # courier
        'uae_account_423800': 'distribution',  # advertising
        'uae_account_420400': 'cost_of_sales',  # customs
        'uae_account_440200': 'cost_of_sales',  # write off inventory
        'uae_account_430700': 'other',  # loss on exchange
        'uae_account_440700': 'other',  # loss on disposal of fixed assets
        'uae_account_440800': 'other',  # disposal of a branch
    }
    # the chart places the fixed assets, the income and the direct costs: an account that only its type places there
    # is listed as unmapped
    TYPE_RULES = {
        **GccLayout.TYPE_RULES,
        'asset_fixed': ('ppe', False),
        'income': ('revenue', False),
        'income_other': ('other_income', False),
        'expense_direct_cost': ('cost_of_sales', False),
    }
