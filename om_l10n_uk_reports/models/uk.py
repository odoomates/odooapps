"""The UK statutory formats of Schedule 1 to the Small Companies and Groups (Accounts and Directors' Report)
Regulations 2008 (SI 2008/409) as data: the items of the Balance Sheet Format 1, of the Profit and Loss Account
Formats 1 and 2, of the micro-entity formats (Section C), and where the accounts of the UK chart of accounts of
the localization (``l10n_uk``, chart ``uk``) go, by the prefix of their code.

Nothing here reads the database: the reports give the balances, these tables say where they go.

Every balance sheet account gets a category, the sub-item of Balance Sheet Format 1 it belongs to; every income
or expense account a nature (the item of Format 2 it belongs to) and, for the operating expenses, a function
(cost of sales, distribution costs or administrative expenses: the items of Format 1). The micro-entity formats
add these up by letter.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the charts of accounts of l10n_uk: Great Britain and Northern Ireland
UK_CHARTS = ('uk', 'xi')

# the labels of the categories and of the lines, by key
LABELS = {
    # balance sheet, Format 1 (Section B)
    'a_capital_unpaid': _lt("A. Called up share capital not paid"),
    'b_title': _lt("B. Fixed assets"),
    'b1_title': _lt("I. Intangible assets"),
    'b1_goodwill': _lt("1. Goodwill"),
    'b1_other_intangible': _lt("2. Other intangible assets"),
    'b2_title': _lt("II. Tangible assets"),
    'b2_land_buildings': _lt("1. Land and buildings"),
    'b2_plant': _lt("2. Plant and machinery etc."),
    'b3_title': _lt("III. Investments"),
    'b3_shares_group': _lt("1. Shares in group undertakings and participating interests"),
    'b3_loans_group': _lt("2. Loans to group undertakings and undertakings in which the company has a "
                          "participating interest"),
    'b3_other_investments': _lt("3. Other investments other than loans"),
    'b3_other': _lt("4. Other investments"),
    'b_total': _lt("Total fixed assets"),
    'c_title': _lt("C. Current assets"),
    'c1_title': _lt("I. Stocks"),
    'c1_stocks': _lt("1. Stocks"),
    'c1_payments_on_account': _lt("2. Payments on account"),
    'c2_title': _lt("II. Debtors"),
    'c2_trade_debtors': _lt("1. Trade debtors"),
    'c2_group_debtors': _lt("2. Amounts owed by group undertakings and undertakings in which the company has a "
                            "participating interest"),
    'c2_other_debtors': _lt("3. Other debtors"),
    'c3_title': _lt("III. Investments"),
    'c3_shares_group': _lt("1. Shares in group undertakings"),
    'c3_other_investments': _lt("2. Other investments"),
    'c4_cash': _lt("IV. Cash at bank and in hand"),
    'c_total': _lt("Total current assets"),
    'd_prepayments': _lt("D. Prepayments and accrued income"),
    'e_title': _lt("E. Creditors: amounts falling due within one year"),
    'e1_bank': _lt("1. Bank loans and overdrafts"),
    'e2_trade_creditors': _lt("2. Trade creditors"),
    'e3_group': _lt("3. Amounts owed to group undertakings and undertakings in which the company has a "
                    "participating interest"),
    'e4_other_creditors': _lt("4. Other creditors"),
    'e_total': _lt("Total creditors due within one year"),
    'f_net_current': _lt("F. Net current assets (liabilities)"),
    'g_total_less_current': _lt("G. Total assets less current liabilities"),
    'h_title': _lt("H. Creditors: amounts falling due after more than one year"),
    'h1_bank': _lt("1. Bank loans and overdrafts (after one year)"),
    'h2_trade_creditors': _lt("2. Trade creditors (after one year)"),
    'h3_group': _lt("3. Amounts owed to group undertakings and undertakings in which the company has a "
                    "participating interest (after one year)"),
    'h4_other_creditors': _lt("4. Other creditors (after one year)"),
    'h_total': _lt("Total creditors due after more than one year"),
    'i_provisions': _lt("I. Provisions for liabilities"),
    'j_accruals': _lt("J. Accruals and deferred income"),
    'net_assets': _lt("Net assets"),
    'k_title': _lt("K. Capital and reserves"),
    'k1_share_capital': _lt("I. Called up share capital"),
    'k2_share_premium': _lt("II. Share premium account"),
    'k3_revaluation': _lt("III. Revaluation reserve"),
    'k4_other_reserves': _lt("IV. Other reserves"),
    'k5_profit_loss': _lt("V. Profit and loss account"),
    'k_total': _lt("Total capital and reserves"),
    # micro-entity balance sheet (Section C, Format 1)
    'm_a': _lt("A. Called up share capital not paid"),
    'm_b': _lt("B. Fixed assets"),
    'm_c': _lt("C. Current assets"),
    'm_d': _lt("D. Prepayments and accrued income"),
    'm_e': _lt("E. Creditors: amounts falling due within one year"),
    'm_f': _lt("F. Net current assets (liabilities)"),
    'm_g': _lt("G. Total assets less current liabilities"),
    'm_h': _lt("H. Creditors: amounts falling due after more than one year"),
    'm_i': _lt("I. Provisions for liabilities"),
    'm_j': _lt("J. Accruals and deferred income"),
    'm_net_assets': _lt("Net assets"),
    'm_k': _lt("K. Capital and reserves"),
    # natures of the income and expenses (Format 2 items), also the categories of the mapping
    'turnover': _lt("Turnover"),
    'change_in_stocks': _lt("Change in stocks of finished goods and in work in progress"),
    'own_work': _lt("Own work capitalised"),
    'other_operating_income': _lt("Other operating income"),
    'raw_materials': _lt("Raw materials and consumables"),
    'external_charges': _lt("Other external charges"),
    'wages': _lt("Wages and salaries"),
    'social_security': _lt("Social security costs"),
    'pension': _lt("Other pension costs"),
    'depreciation': _lt("Depreciation and other amounts written off tangible and intangible fixed assets"),
    'current_asset_writeoff': _lt("Amounts written off current assets (exceptional)"),
    'other_operating_expenses': _lt("Other operating expenses"),
    'income_group_shares': _lt("Income from shares in group undertakings"),
    'income_participating': _lt("Income from participating interests"),
    'income_investments': _lt("Income from other fixed asset investments"),
    'interest_receivable': _lt("Other interest receivable and similar income"),
    'investments_written_off': _lt("Amounts written off investments"),
    'interest_payable': _lt("Interest payable and similar expenses"),
    'tax': _lt("Tax on profit or loss"),
    'other_taxes': _lt("Other taxes not shown under the above items"),
    # functions of the operating expenses (Format 1 items)
    'cost_of_sales': _lt("Cost of sales"),
    'distribution': _lt("Distribution costs"),
    'administrative': _lt("Administrative expenses"),
    # profit and loss account, Format 1
    'p1_1': _lt("1. Turnover"),
    'p1_2': _lt("2. Cost of sales"),
    'p1_3': _lt("3. Gross profit or loss"),
    'p1_4': _lt("4. Distribution costs"),
    'p1_5': _lt("5. Administrative expenses"),
    'p1_6': _lt("6. Other operating income"),
    'p1_7': _lt("7. Income from shares in group undertakings"),
    'p1_8': _lt("8. Income from participating interests"),
    'p1_9': _lt("9. Income from other fixed asset investments"),
    'p1_10': _lt("10. Other interest receivable and similar income"),
    'p1_11': _lt("11. Amounts written off investments"),
    'p1_12': _lt("12. Interest payable and similar expenses"),
    'p1_13': _lt("13. Tax on profit or loss"),
    'p1_14': _lt("14. Profit or loss after taxation"),
    'p1_19': _lt("19. Other taxes not shown under the above items"),
    'p1_20': _lt("20. Profit or loss for the financial year"),
    # profit and loss account, Format 2
    'p2_1': _lt("1. Turnover"),
    'p2_2': _lt("2. Change in stocks of finished goods and in work in progress"),
    'p2_3': _lt("3. Own work capitalised"),
    'p2_4': _lt("4. Other operating income"),
    'p2_5a': _lt("5. (a) Raw materials and consumables"),
    'p2_5b': _lt("5. (b) Other external charges"),
    'p2_6_title': _lt("6. Staff costs"),
    'p2_6a': _lt("(a) Wages and salaries"),
    'p2_6b': _lt("(b) Social security costs"),
    'p2_6c': _lt("(c) Other pension costs"),
    'p2_7a': _lt("7. (a) Depreciation and other amounts written off tangible and intangible fixed assets"),
    'p2_7b': _lt("7. (b) Amounts written off current assets, to the extent that they exceed write-offs which "
                 "are normal in the undertaking concerned"),
    'p2_8': _lt("8. Other operating expenses"),
    'p2_9': _lt("9. Income from shares in group undertakings"),
    'p2_10': _lt("10. Income from participating interests"),
    'p2_11': _lt("11. Income from other fixed asset investments"),
    'p2_12': _lt("12. Other interest receivable and similar income"),
    'p2_13': _lt("13. Amounts written off investments"),
    'p2_14': _lt("14. Interest payable and similar expenses"),
    'p2_15': _lt("15. Tax on profit or loss"),
    'p2_16': _lt("16. Profit or loss after taxation"),
    'p2_21': _lt("21. Other taxes not shown under the above items"),
    'p2_22': _lt("22. Profit or loss for the financial year"),
    # micro-entity profit and loss account (Section C)
    'pm_a': _lt("A. Turnover"),
    'pm_b': _lt("B. Other income"),
    'pm_c': _lt("C. Cost of raw materials and consumables"),
    'pm_d': _lt("D. Staff costs"),
    'pm_e': _lt("E. Depreciation and other amounts written off assets"),
    'pm_f': _lt("F. Other charges"),
    'pm_g': _lt("G. Tax"),
    'pm_h': _lt("H. Profit or loss"),
}

# ----------------------------------------------------------------------
# Balance sheet
# ----------------------------------------------------------------------

ASSET_CATEGORIES = (
    'a_capital_unpaid', 'b1_goodwill', 'b1_other_intangible', 'b2_land_buildings', 'b2_plant', 'b3_shares_group',
    'b3_loans_group', 'b3_other_investments', 'b3_other', 'c1_stocks', 'c1_payments_on_account', 'c2_trade_debtors',
    'c2_group_debtors', 'c2_other_debtors', 'c3_shares_group', 'c3_other_investments', 'c4_cash', 'd_prepayments',
)
LIABILITY_CATEGORIES = (
    'e1_bank', 'e2_trade_creditors', 'e3_group', 'e4_other_creditors', 'h1_bank', 'h2_trade_creditors', 'h3_group',
    'h4_other_creditors', 'i_provisions', 'j_accruals', 'k1_share_capital', 'k2_share_premium', 'k3_revaluation',
    'k4_other_reserves', 'k5_profit_loss',
)
BS_CATEGORIES = ASSET_CATEGORIES + LIABILITY_CATEGORIES

# the side an account lands on when its balance is the other way: a customer in credit is another creditor, a
# vendor in debit another debtor, a bank account in overdraft a bank overdraft
OTHER_SIDE = {
    'c2_trade_debtors': 'e4_other_creditors',
    'e2_trade_creditors': 'c2_other_debtors',
    'c4_cash': 'e1_bank',
}

# rows: (kind, key, level, extra) - kind 'title' (heading), 'line' (a category), 'total' ([(sign, key)])
BALANCE_SHEET = [
    ('line', 'a_capital_unpaid', 0, None),
    ('title', 'b_title', 0, None),
    ('title', 'b1_title', 1, None),
    ('line', 'b1_goodwill', 2, None),
    ('line', 'b1_other_intangible', 2, None),
    ('title', 'b2_title', 1, None),
    ('line', 'b2_land_buildings', 2, None),
    ('line', 'b2_plant', 2, None),
    ('title', 'b3_title', 1, None),
    ('line', 'b3_shares_group', 2, None),
    ('line', 'b3_loans_group', 2, None),
    ('line', 'b3_other_investments', 2, None),
    ('line', 'b3_other', 2, None),
    ('total', 'b_total', 1, [(1, 'b1_goodwill'), (1, 'b1_other_intangible'), (1, 'b2_land_buildings'),
                             (1, 'b2_plant'), (1, 'b3_shares_group'), (1, 'b3_loans_group'),
                             (1, 'b3_other_investments'), (1, 'b3_other')]),
    ('title', 'c_title', 0, None),
    ('title', 'c1_title', 1, None),
    ('line', 'c1_stocks', 2, None),
    ('line', 'c1_payments_on_account', 2, None),
    ('title', 'c2_title', 1, None),
    ('line', 'c2_trade_debtors', 2, None),
    ('line', 'c2_group_debtors', 2, None),
    ('line', 'c2_other_debtors', 2, None),
    ('title', 'c3_title', 1, None),
    ('line', 'c3_shares_group', 2, None),
    ('line', 'c3_other_investments', 2, None),
    ('line', 'c4_cash', 1, None),
    ('total', 'c_total', 1, [(1, 'c1_stocks'), (1, 'c1_payments_on_account'), (1, 'c2_trade_debtors'),
                             (1, 'c2_group_debtors'), (1, 'c2_other_debtors'), (1, 'c3_shares_group'),
                             (1, 'c3_other_investments'), (1, 'c4_cash')]),
    ('line', 'd_prepayments', 0, None),
    ('title', 'e_title', 0, None),
    ('line', 'e1_bank', 1, None),
    ('line', 'e2_trade_creditors', 1, None),
    ('line', 'e3_group', 1, None),
    ('line', 'e4_other_creditors', 1, None),
    ('total', 'e_total', 1, [(1, 'e1_bank'), (1, 'e2_trade_creditors'), (1, 'e3_group'),
                             (1, 'e4_other_creditors')]),
    ('total', 'f_net_current', 0, [(1, 'c_total'), (1, 'd_prepayments'), (-1, 'e_total')]),
    ('total', 'g_total_less_current', 0, [(1, 'a_capital_unpaid'), (1, 'b_total'), (1, 'f_net_current')]),
    ('title', 'h_title', 0, None),
    ('line', 'h1_bank', 1, None),
    ('line', 'h2_trade_creditors', 1, None),
    ('line', 'h3_group', 1, None),
    ('line', 'h4_other_creditors', 1, None),
    ('total', 'h_total', 1, [(1, 'h1_bank'), (1, 'h2_trade_creditors'), (1, 'h3_group'),
                             (1, 'h4_other_creditors')]),
    ('line', 'i_provisions', 0, None),
    ('line', 'j_accruals', 0, None),
    ('total', 'net_assets', 0, [(1, 'g_total_less_current'), (-1, 'h_total'), (-1, 'i_provisions'),
                                (-1, 'j_accruals')]),
    ('title', 'k_title', 0, None),
    ('line', 'k1_share_capital', 1, None),
    ('line', 'k2_share_premium', 1, None),
    ('line', 'k3_revaluation', 1, None),
    ('line', 'k4_other_reserves', 1, None),
    ('line', 'k5_profit_loss', 1, None),
    ('total', 'k_total', 0, [(1, 'k1_share_capital'), (1, 'k2_share_premium'), (1, 'k3_revaluation'),
                             (1, 'k4_other_reserves'), (1, 'k5_profit_loss')]),
]

# micro-entity balance sheet: each letter adds up the categories of Format 1 with the same letter
MICRO_BS_LETTERS = {
    'm_a': ('a_',), 'm_b': ('b',), 'm_c': ('c',), 'm_d': ('d_',), 'm_e': ('e',), 'm_h': ('h',),
    'm_i': ('i_',), 'm_j': ('j_',), 'm_k': ('k',),
}
MICRO_BALANCE_SHEET = [
    ('line', 'm_a', 0, None),
    ('line', 'm_b', 0, None),
    ('line', 'm_c', 0, None),
    ('line', 'm_d', 0, None),
    ('line', 'm_e', 0, None),
    ('total', 'm_f', 0, [(1, 'm_c'), (1, 'm_d'), (-1, 'm_e')]),
    ('total', 'm_g', 0, [(1, 'm_a'), (1, 'm_b'), (1, 'm_f')]),
    ('line', 'm_h', 0, None),
    ('line', 'm_i', 0, None),
    ('line', 'm_j', 0, None),
    ('total', 'm_net_assets', 0, [(1, 'm_g'), (-1, 'm_h'), (-1, 'm_i'), (-1, 'm_j')]),
    ('line', 'm_k', 0, None),
]


def micro_bs_line(category):
    """The letter of the micro-entity balance sheet of a category of Format 1."""
    return next(line for line, prefixes in MICRO_BS_LETTERS.items() if category.startswith(prefixes))


# ----------------------------------------------------------------------
# Profit and loss account
# ----------------------------------------------------------------------

# natures: +1 an income (shown positive when in credit), -1 an expense (shown positive when in debit)
NATURES = {
    'turnover': 1, 'change_in_stocks': 1, 'own_work': 1, 'other_operating_income': 1,
    'raw_materials': -1, 'external_charges': -1, 'wages': -1, 'social_security': -1, 'pension': -1,
    'depreciation': -1, 'current_asset_writeoff': -1, 'other_operating_expenses': -1,
    'income_group_shares': 1, 'income_participating': 1, 'income_investments': 1, 'interest_receivable': 1,
    'investments_written_off': -1, 'interest_payable': -1, 'tax': -1, 'other_taxes': -1,
}
PL_CATEGORIES = tuple(NATURES)
# the operating natures: in Format 1 they go to the line of their function
OPERATING = ('change_in_stocks', 'own_work', 'raw_materials', 'external_charges', 'wages', 'social_security',
             'pension', 'depreciation', 'current_asset_writeoff', 'other_operating_expenses')
FUNCTIONS = ('cost_of_sales', 'distribution', 'administrative')
# the function of an operating nature when the account has none
DEFAULT_FUNCTION = {
    'change_in_stocks': 'cost_of_sales', 'own_work': 'cost_of_sales', 'raw_materials': 'cost_of_sales',
    'external_charges': 'administrative', 'wages': 'administrative', 'social_security': 'administrative',
    'pension': 'administrative', 'depreciation': 'administrative', 'current_asset_writeoff': 'administrative',
    'other_operating_expenses': 'administrative',
}

# Format 1: nature (or function) -> line; lines: +1 income, -1 expense
F1_LINES = {
    'turnover': 'p1_1', 'cost_of_sales': 'p1_2', 'distribution': 'p1_4', 'administrative': 'p1_5',
    'other_operating_income': 'p1_6', 'income_group_shares': 'p1_7', 'income_participating': 'p1_8',
    'income_investments': 'p1_9', 'interest_receivable': 'p1_10', 'investments_written_off': 'p1_11',
    'interest_payable': 'p1_12', 'tax': 'p1_13', 'other_taxes': 'p1_19',
}
FORMAT_1 = [
    ('line', 'p1_1', 0, 1),
    ('line', 'p1_2', 0, -1),
    ('total', 'p1_3', 0, [(1, 'p1_1'), (-1, 'p1_2')]),
    ('line', 'p1_4', 0, -1),
    ('line', 'p1_5', 0, -1),
    ('line', 'p1_6', 0, 1),
    ('line', 'p1_7', 0, 1),
    ('line', 'p1_8', 0, 1),
    ('line', 'p1_9', 0, 1),
    ('line', 'p1_10', 0, 1),
    ('line', 'p1_11', 0, -1),
    ('line', 'p1_12', 0, -1),
    ('line', 'p1_13', 0, -1),
    ('total', 'p1_14', 0, [(1, 'p1_3'), (-1, 'p1_4'), (-1, 'p1_5'), (1, 'p1_6'), (1, 'p1_7'), (1, 'p1_8'),
                           (1, 'p1_9'), (1, 'p1_10'), (-1, 'p1_11'), (-1, 'p1_12'), (-1, 'p1_13')]),
    ('line', 'p1_19', 0, -1),
    ('total', 'p1_20', 0, [(1, 'p1_14'), (-1, 'p1_19')]),
]

F2_LINES = {
    'turnover': 'p2_1', 'change_in_stocks': 'p2_2', 'own_work': 'p2_3', 'other_operating_income': 'p2_4',
    'raw_materials': 'p2_5a', 'external_charges': 'p2_5b', 'wages': 'p2_6a', 'social_security': 'p2_6b',
    'pension': 'p2_6c', 'depreciation': 'p2_7a', 'current_asset_writeoff': 'p2_7b',
    'other_operating_expenses': 'p2_8', 'income_group_shares': 'p2_9', 'income_participating': 'p2_10',
    'income_investments': 'p2_11', 'interest_receivable': 'p2_12', 'investments_written_off': 'p2_13',
    'interest_payable': 'p2_14', 'tax': 'p2_15', 'other_taxes': 'p2_21',
}
FORMAT_2 = [
    ('line', 'p2_1', 0, 1),
    ('line', 'p2_2', 0, 1),
    ('line', 'p2_3', 0, 1),
    ('line', 'p2_4', 0, 1),
    ('line', 'p2_5a', 0, -1),
    ('line', 'p2_5b', 0, -1),
    ('title', 'p2_6_title', 0, None),
    ('line', 'p2_6a', 1, -1),
    ('line', 'p2_6b', 1, -1),
    ('line', 'p2_6c', 1, -1),
    ('line', 'p2_7a', 0, -1),
    ('line', 'p2_7b', 0, -1),
    ('line', 'p2_8', 0, -1),
    ('line', 'p2_9', 0, 1),
    ('line', 'p2_10', 0, 1),
    ('line', 'p2_11', 0, 1),
    ('line', 'p2_12', 0, 1),
    ('line', 'p2_13', 0, -1),
    ('line', 'p2_14', 0, -1),
    ('line', 'p2_15', 0, -1),
    ('total', 'p2_16', 0, [(1, 'p2_1'), (1, 'p2_2'), (1, 'p2_3'), (1, 'p2_4'), (-1, 'p2_5a'), (-1, 'p2_5b'),
                           (-1, 'p2_6a'), (-1, 'p2_6b'), (-1, 'p2_6c'), (-1, 'p2_7a'), (-1, 'p2_7b'),
                           (-1, 'p2_8'), (1, 'p2_9'), (1, 'p2_10'), (1, 'p2_11'), (1, 'p2_12'), (-1, 'p2_13'),
                           (-1, 'p2_14'), (-1, 'p2_15')]),
    ('line', 'p2_21', 0, -1),
    ('total', 'p2_22', 0, [(1, 'p2_16'), (-1, 'p2_21')]),
]

# micro-entity: nature -> letter. UNCONFIRMED: the change in stocks under C (cost of raw materials and
# consumables), own work capitalised and all financial income under B (other income), interest payable under F
# (other charges), amounts written off investments under E; to check with a UK accountant.
MICRO_LINES = {
    'turnover': 'pm_a', 'own_work': 'pm_b', 'other_operating_income': 'pm_b', 'income_group_shares': 'pm_b',
    'income_participating': 'pm_b', 'income_investments': 'pm_b', 'interest_receivable': 'pm_b',
    'change_in_stocks': 'pm_c', 'raw_materials': 'pm_c',
    'wages': 'pm_d', 'social_security': 'pm_d', 'pension': 'pm_d',
    'depreciation': 'pm_e', 'current_asset_writeoff': 'pm_e', 'investments_written_off': 'pm_e',
    'external_charges': 'pm_f', 'other_operating_expenses': 'pm_f', 'interest_payable': 'pm_f',
    'tax': 'pm_g', 'other_taxes': 'pm_g',
}
MICRO_PL = [
    ('line', 'pm_a', 0, 1),
    ('line', 'pm_b', 0, 1),
    ('line', 'pm_c', 0, -1),
    ('line', 'pm_d', 0, -1),
    ('line', 'pm_e', 0, -1),
    ('line', 'pm_f', 0, -1),
    ('line', 'pm_g', 0, -1),
    ('total', 'pm_h', 0, [(1, 'pm_a'), (1, 'pm_b'), (-1, 'pm_c'), (-1, 'pm_d'), (-1, 'pm_e'), (-1, 'pm_f'),
                          (-1, 'pm_g')]),
]

# ----------------------------------------------------------------------
# The UK chart of accounts of l10n_uk (chart 'uk', 6 digits): longest code prefix -> rule
# ----------------------------------------------------------------------

# balance sheet: a category, or (category when in debit, category when in credit)
CHART_BS = {
    '001': 'b2_plant',               # technology (computer equipment) and its depreciation
    '002': 'b1_other_intangible',    # patents and trademarks
    '003': 'b2_plant',               # installations
    '004': 'b2_land_buildings',      # land, buildings
    '005': 'b2_plant',               # vehicles
    '006': 'b2_plant',               # furniture and material
    '007': 'b2_plant',               # plant and machinery
    '008': 'b2_land_buildings',      # other property
    '009': 'b2_plant',               # vehicle accessories
    '1001': 'c1_stocks', '1002': 'c1_stocks', '1003': 'c1_stocks',
    '1100': 'c2_trade_debtors', '1104': 'c2_trade_debtors',
    '1101': 'c2_other_debtors', '1102': 'c2_other_debtors',
    '1103': 'd_prepayments',
    '1105': 'c2_other_debtors',      # CIS deductions suffered (om_l10n_uk_cis)
    '1200': 'c4_cash', '1210': 'c4_cash', '1220': 'c4_cash',
    '1240': ('c2_other_debtors', 'e4_other_creditors'),   # company credit card
    '2100': 'e2_trade_creditors',
    '2101': 'e4_other_creditors', '2102': 'e4_other_creditors',
    '2109': 'j_accruals',
    '2150': 'c2_trade_debtors',      # bad debt provision: shown net of the trade debtors
    '2200': ('c2_other_debtors', 'e4_other_creditors'),   # VAT control accounts
    '2201': ('c2_other_debtors', 'e4_other_creditors'),
    '2202': ('c2_other_debtors', 'e4_other_creditors'),
    '2204': ('c2_other_debtors', 'e4_other_creditors'),
    '2210': ('c2_other_debtors', 'e4_other_creditors'),   # PAYE and NI
    '2211': ('c2_other_debtors', 'e4_other_creditors'),   # CIS deductions payable (om_l10n_uk_cis)
    '2219': ('c2_other_debtors', 'e4_other_creditors'),   # withholding tax base (om_l10n_uk_cis)
    '2220': ('c2_other_debtors', 'e4_other_creditors'),   # net wages
    '2230': ('c2_other_debtors', 'e4_other_creditors'),   # pension fund
    '2320': ('c2_other_debtors', 'e4_other_creditors'),   # corporation tax
    # loans, hire purchase and mortgages are current liabilities in the chart: the part due after more than one
    # year is moved to H by the mapping of the company
    '2300': 'e1_bank', '2330': 'e1_bank',
    '2310': 'e4_other_creditors',
    '3000': 'k1_share_capital', '3010': 'k2_share_premium', '3020': 'k3_revaluation', '3030': 'k4_other_reserves',
    '9999': 'k5_profit_loss',
}

# income and expenses: (nature, function or None)
CHART_PL = {
    '400': ('turnover', None),
    '490': ('interest_receivable', None),
    '491': ('income_investments', None),
    '5': ('raw_materials', 'cost_of_sales'),
    '600': ('external_charges', 'distribution'),      # advertising, exhibitions, PR
    '603': ('external_charges', 'distribution'),      # shipping
    '610': ('external_charges', 'distribution'),      # business gifts
    '620': ('other_operating_expenses', 'administrative'),
    '630': ('raw_materials', 'cost_of_sales'),
    '640': ('raw_materials', 'cost_of_sales'),
    '650': ('external_charges', 'cost_of_sales'),     # studies and works
    '660': ('raw_materials', 'cost_of_sales'),        # goods for resale
    '670': ('social_security', 'administrative'),
    '680': ('other_operating_expenses', 'administrative'),
    '690': ('external_charges', 'cost_of_sales'),     # import fees
    '7000': ('pension', 'administrative'),            # directors pension
    '7001': ('wages', 'administrative'),
    '7010': ('wages', 'administrative'),
    '7011': ('wages', 'administrative'),
    '7012': ('social_security', 'administrative'),    # employers NIC
    '702': ('external_charges', 'cost_of_sales'),     # general subcontracting
    '703': ('wages', 'administrative'),
    '71': ('external_charges', 'administrative'),     # rent, utilities, maintenance
    '72': ('external_charges', 'administrative'),
    '73': ('external_charges', 'administrative'),
    '74': ('external_charges', 'administrative'),
    '75': ('external_charges', 'administrative'),
    '76': ('external_charges', 'administrative'),     # accounting, audit, consultancy, legal
    '770': ('other_operating_expenses', 'administrative'),   # exchange differences
    '771': ('other_operating_expenses', 'administrative'),
    '785': ('other_operating_expenses', 'administrative'),   # bad debts
    '790': ('interest_payable', None),
    '791': ('external_charges', 'administrative'),    # bank fees
    '80': ('depreciation', 'administrative'),
    '81': ('external_charges', 'administrative'),
    '82': ('other_operating_expenses', 'administrative'),    # donations
    '83': ('external_charges', 'administrative'),
    '84': ('external_charges', 'administrative'),
    '85': ('external_charges', 'administrative'),
    '86': ('external_charges', 'administrative'),
    '87': ('external_charges', 'administrative'),
    '880': ('tax', None),
    '900': ('other_operating_income', None),          # profits and losses on disposals of assets
}

# by account type, when neither the mapping nor the chart place the account: (rule, known). Unknown ones are
# reported as unmapped.
TYPE_RULES = {
    'asset_receivable': ('c2_trade_debtors', True),
    'asset_cash': ('c4_cash', True),
    'asset_current': ('c2_other_debtors', False),
    'asset_non_current': ('b3_other', False),
    'asset_prepayments': ('d_prepayments', True),
    'asset_fixed': ('b2_plant', False),
    'liability_payable': ('e2_trade_creditors', True),
    'liability_credit_card': ('e4_other_creditors', True),
    'liability_current': ('e4_other_creditors', False),
    'liability_non_current': ('h4_other_creditors', False),
    'equity': ('k4_other_reserves', False),
    'equity_unaffected': ('k5_profit_loss', True),
    'equity_retained': ('k5_profit_loss', True),
    'income': (('turnover', None), False),
    'income_other': (('other_operating_income', None), False),
    'expense': (('other_operating_expenses', 'administrative'), False),
    'expense_depreciation': (('depreciation', 'administrative'), True),
    'expense_direct_cost': (('raw_materials', 'cost_of_sales'), True),
}


def longest_prefix(table, code):
    for size in range(len(code), 0, -1):
        rule = table.get(code[:size])
        if rule:
            return rule
    return None
