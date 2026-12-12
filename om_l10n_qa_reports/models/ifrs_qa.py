"""Where the accounts of the Qatari chart of accounts of Odoo (l10n_qa, chart 'qa') go in the IFRS statements: by the
template id of the account (the part of its xml id after the company), then by the template id of its parent account
(the groups of the chart), then by the first digits of its code for the accounts added to the chart, and last by its
type. The lines of the statements are those of the GCC layout, with the legal reserve of the Qatari companies."""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import template_rules
from odoo.addons.om_l10n_gcc.models.ifrs_gcc import GccLayout

_lt = LazyTranslate(__name__)

SIDE = ('other_receivables', 'other_payables')


class QatarLayout(GccLayout):
    key = 'qatar'
    CHARTS = ('qa',)
    COUNTRIES = ('qa',)
    CATEGORY_LABELS = {
        **GccLayout.CATEGORY_LABELS,
        'statutory_reserve': _lt("Legal reserve"),
    }
    LABELS = {
        **GccLayout.LABELS,
        'statutory_reserve': _lt("Legal reserve"),
        'soce_statutory_reserve': _lt("Legal reserve"),
    }
    TEMPLATE_RULES = {
        **template_rules(
            'qa_account_',
            cash='100103 100104',
            other_receivables='100107 100203',
            c_financial='100301 100302 100303 100304',
            prepayments='100401 100402 100403 100404 100405 100406 100407 100408 100409 100410 100411 100412 '
                        '100413 100414 100415 100416',
            inventories='100501 100502 100503 100504 100505',
            ppe='100601 100602 100603 100604 100605 100606 100607',
            intangibles='100701',
            rou_assets='100801 100802',
            trade_payables='200101 200102',
            other_payables='200103 200104 200201 200202 200203 200204 200205 200301 200302 200303 200304 200305 '
                           '200306 200501 200502',
            contract_liabilities='200401',
            eosb='200503',
            current_tax_liab='200504',
            retained_earnings='300100 300101',
            revenue='400100 400101 400102 400103 400104 400105',
            other_income='400201 400301 400302 400303 400304',
            cost_of_sales='500101 500102',
            employee='500201 500202 500301 500302 500303 500304 500305 500306 500307 500308 500309',
            other_expenses='500200 500203 500401 500402 500403 500404 500501 500502 500503 500504 500505 500506 '
                           '500601 500602 500701 500702 500703 500802 500901 500902 500903 500905 500906 500907 '
                           '500908 500909 501101 501102 501103 501104 501105 501106 501107',
            finance_costs='500603',
            income_tax='500651',
            depreciation='500801 500803 500804 500805 500851',
            impairment='500904',
        ),
        # the groups of the chart, for the accounts added under them
        **template_rules(
            'qa_group_',
            c_financial='05',
            prepayments='06',
            inventories='07',
            ppe='08',
            rou_assets='10',
            intangibles='09',
            other_payables='12 13',
            contract_liabilities='14',
            nc_provisions='15',
            revenue='17',
            other_income='18 19',
            cost_of_sales='20',
            employee='21 22',
            other_expenses='23 24 27 30 31',
            finance_costs='25',
            income_tax='26',
            depreciation='28 29',
        ),
        **GccLayout.TEMPLATE_RULES,
        # on the side of their balance: the bank suspense account, the card receipts not yet paid out, the VAT and
        # the other taxes (VAT is not in force in Qatar)
        'qa_account_100102': SIDE,
        'qa_account_100106': SIDE,
        'qa_account_200901': SIDE,
        'qa_account_200902': SIDE,
        'qa_account_200903': SIDE,
        'qa_account_200904': SIDE,
        'qa_account_200905': SIDE,
        'qa_account_200906': SIDE,
        'qa_group_16': SIDE,
    }
    # the accounts added to a company keeping the chart 'qa' without a parent account, by the first digits of their
    # code: the codes of the groups of the chart
    CODE_RULES = {
        '1003': 'c_financial', '1004': 'prepayments', '1005': 'inventories', '1006': 'ppe', '1007': 'intangibles',
        '1008': 'rou_assets', '2002': 'other_payables', '2003': 'other_payables', '2004': 'contract_liabilities',
        '2005': 'nc_provisions', '2009': SIDE, '4001': 'revenue', '4002': 'other_income', '4003': 'other_income',
        '5001': 'cost_of_sales', '5002': 'employee', '5003': 'employee', '5004': 'other_expenses',
        '5005': 'other_expenses', '5007': 'other_expenses', '5009': 'other_expenses', '5011': 'other_expenses',
        # 500600-500649 finance expenses, 500650-500699 income tax, 500800-500899 depreciation
        **{'5006%d' % digit: 'finance_costs' for digit in range(5)},
        **{'5006%d' % digit: 'income_tax' for digit in range(5, 10)},
        '5008': 'depreciation',
    }
    # the function of the expenses of the chart that are not administrative
    FUNCTION_TEMPLATES = {
        'qa_account_500306': 'distribution',  # sales commission
        'qa_account_500402': 'distribution',  # warehouse rent
        'qa_account_500701': 'distribution',  # advertising
        'qa_account_500905': 'cost_of_sales',  # write off inventory
        'qa_account_500901': 'other',  # loss on fixed assets disposal
        'qa_account_500903': 'other',  # loss on exchange
        'qa_account_500908': 'other',  # other non-operating expenses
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
