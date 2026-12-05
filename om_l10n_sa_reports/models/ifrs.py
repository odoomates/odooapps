"""The IFRS statements of a Saudi company as data: the categories an account can be mapped to, where the accounts
of the Saudi chart of accounts of Odoo (l10n_sa, chart 'sa') go, and the lines of the Statement of Financial
Position, the Statement of Profit or Loss and Other Comprehensive Income (by nature or by function), the Statement
of Cash Flows (indirect method) and the Statement of Changes in Equity.

Nothing here reads the database: the reports give the balances, these tables say where they go.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# ---------------------------------------------------------------------------------------------------------------
# Categories: what an account is, in IFRS terms. A category lands on one line of each statement.
# ---------------------------------------------------------------------------------------------------------------

CATEGORY_LABELS = {
    # non-current assets
    'ppe': _lt("Property, plant and equipment"),
    'right_of_use': _lt("Right-of-use assets"),
    'investment_property': _lt("Investment property"),
    'intangibles': _lt("Intangible assets"),
    'goodwill': _lt("Goodwill"),
    'nc_investments': _lt("Investments, non-current"),
    'deferred_tax_assets': _lt("Deferred tax assets"),
    'other_nc_assets': _lt("Other non-current assets"),
    # current assets
    'inventories': _lt("Inventories"),
    'trade_receivables': _lt("Trade receivables"),
    'prepayments': _lt("Prepayments and other receivables"),
    'c_investments': _lt("Short-term investments and deposits"),
    'cash': _lt("Cash and cash equivalents"),
    # equity
    'share_capital': _lt("Share capital"),
    'statutory_reserve': _lt("Statutory reserve"),
    'other_reserves': _lt("Other reserves"),
    'retained_earnings': _lt("Retained earnings"),
    'dividends': _lt("Dividends"),
    # non-current liabilities
    'lt_borrowings': _lt("Borrowings, non-current"),
    'lt_lease': _lt("Lease liabilities, non-current"),
    'employee_benefits': _lt("Employee benefit obligations (end of service)"),
    'deferred_tax_liab': _lt("Deferred tax liabilities"),
    'other_nc_liab': _lt("Other non-current liabilities"),
    # current liabilities
    'trade_payables': _lt("Trade payables"),
    'other_payables': _lt("Accrued expenses and other payables"),
    'contract_liab': _lt("Contract liabilities"),
    'st_borrowings': _lt("Borrowings, current"),
    'st_lease': _lt("Lease liabilities, current"),
    'st_provisions': _lt("Provisions"),
    'zakat_tax_payable': _lt("Zakat and income tax payable"),
    # statement of profit or loss and other comprehensive income
    'revenue': _lt("Revenue"),
    'cost_of_sales': _lt("Cost of revenue"),
    'materials': _lt("Raw materials and consumables used"),
    'inventory_change': _lt("Changes in inventories"),
    'employee': _lt("Employee benefits expense"),
    'depreciation': _lt("Depreciation and amortisation"),
    'selling': _lt("Selling and distribution expenses"),
    'admin': _lt("General and administrative expenses"),
    'impairment': _lt("Impairment losses on financial assets"),
    'other_expenses': _lt("Other expenses"),
    'other_income': _lt("Other income"),
    'finance_income': _lt("Finance income"),
    'finance_costs': _lt("Finance costs"),
    'zakat': _lt("Zakat"),
    'income_tax': _lt("Income tax"),
    'oci_items': _lt("Other comprehensive income: not reclassified to profit or loss"),
    'oci_reclass': _lt("Other comprehensive income: reclassified to profit or loss"),
}

PL_CATEGORIES = ('revenue', 'cost_of_sales', 'materials', 'inventory_change', 'employee', 'depreciation', 'selling',
                 'admin', 'impairment', 'other_expenses', 'other_income', 'finance_income', 'finance_costs', 'zakat',
                 'income_tax', 'oci_items', 'oci_reclass')
BS_CATEGORIES = tuple(key for key in CATEGORY_LABELS if key not in PL_CATEGORIES)

ASSET_CATEGORIES = ('ppe', 'right_of_use', 'investment_property', 'intangibles', 'goodwill', 'nc_investments',
                    'deferred_tax_assets', 'other_nc_assets', 'inventories', 'trade_receivables', 'prepayments',
                    'c_investments', 'cash')
EQUITY_CATEGORIES = ('share_capital', 'statutory_reserve', 'other_reserves', 'retained_earnings', 'dividends')
# the income and expenses below the profit before zakat and income tax
ZAKAT_TAX = ('zakat', 'income_tax')
OCI = ('oci_items', 'oci_reclass')

# a category that changes side with its balance: (category of a debit balance, category of a credit balance)
SIDES = {
    'cash': ('cash', 'st_borrowings'),
    'trade_receivables': ('trade_receivables', 'contract_liab'),
    'trade_payables': ('prepayments', 'trade_payables'),
}

# ---------------------------------------------------------------------------------------------------------------
# Where the accounts of the Saudi chart of Odoo go: by the template id of the account (the part of its xml id
# after the company), then by the template id of its parent account, then by its code (accounts added to a
# company on the chart 'sa'), and last by its type.
# ---------------------------------------------------------------------------------------------------------------


def _rules(**groups):
    return {template: category for category, templates in groups.items() for template in templates.split()}


TEMPLATE_RULES = _rules(
    intangibles='sa_account_100000 sa_account_106010 sa_account_100109',
    ppe='sa_account_110000 sa_account_100104 sa_account_100105 sa_account_100106 sa_account_100107 '
        'sa_account_100111 sa_account_100113 sa_account_100119 sa_account_100108 sa_account_110900 '
        'sa_account_111000 sa_account_111100 sa_account_100110 sa_account_111300 sa_account_100112',
    right_of_use='sa_account_100101 sa_account_100102',
    inventories='sa_account_120000 sa_account_131100 sa_account_120200 sa_account_120300 sa_account_103016 '
                'sa_account_103017 sa_account_103018 sa_account_103020 sa_account_103019',
    prepayments='sa_account_130000 sa_account_130100 sa_account_104021 sa_account_104022 sa_account_104024 '
                'sa_account_130104 sa_account_104023 sa_account_104025 sa_account_104026 sa_account_104027 '
                'sa_account_104028 sa_account_104029 sa_account_104030 sa_account_104031 sa_account_104032 '
                'sa_account_104033 sa_account_104034 sa_account_104035 sa_account_104036 sa_account_104020 '
                'sa_account_140000 sa_account_104037 sa_account_104038 sa_account_104039 sa_account_104040 '
                'sa_account_102014 sa_account_100103 sa_account_102010 sa_account_104041 sa_account_104043 '
                'sa_account_102015',
    trade_receivables='sa_account_150000 sa_account_102011 sa_account_102012 sa_account_102013',
    cash='sa_account_160000 sa_account_160100 sa_account_160101 sa_account_160102 sa_account_160600 '
         'sa_account_170101 account_journal_payment_debit_account_id account_journal_payment_credit_account_id',
    st_borrowings='sa_account_160200 sa_account_201032 sa_account_160400 sa_account_201033',
    lt_borrowings='sa_account_200000 sa_account_200100 sa_account_200101',
    employee_benefits='sa_account_202001',
    st_provisions='sa_account_201006 sa_account_201005',
    other_payables='sa_account_210000 sa_account_201004 sa_account_201007 sa_account_201009 sa_account_201008 '
                   'sa_account_201010 sa_account_201015 sa_account_201011 sa_account_201014 sa_account_201012 '
                   'sa_account_201013 sa_account_201016 sa_account_210800 sa_account_201020 sa_account_201035 '
                   'sa_account_201030 sa_account_201022 sa_account_201017 sa_account_220201 sa_account_230101 '
                   'sa_account_201003 sa_account_202003 sa_account_240000',
    zakat_tax_payable='sa_account_201019',
    trade_payables='sa_account_201002',
    contract_liab='sa_account_201018 sa_account_240200',
    share_capital='sa_account_601000',
    other_reserves='sa_account_600000 sa_account_602000',
    retained_earnings='sa_account_604000',
    dividends='sa_account_605000',
    cost_of_sales='sa_account_400000 sa_account_400001 sa_account_400002 sa_account_400065 sa_account_400066 '
                  'sa_account_400070',
    materials='sa_account_400063 sa_account_400064',
    employee='sa_account_410000 sa_account_400003 sa_account_400004 sa_account_400005 sa_account_400012 '
             'sa_account_400011 sa_account_400091 sa_account_400007 sa_account_400006 sa_account_400061 '
             'sa_account_400010 sa_account_400009 sa_account_411200 sa_account_400014 sa_account_400030 '
             'sa_account_400013 sa_account_400041 sa_account_400015 sa_account_400008 sa_account_400090',
    admin='sa_account_420000',
    depreciation='sa_account_423900 sa_account_424000 sa_account_401006 sa_account_401001 sa_account_401007 '
                 'sa_account_401002 sa_account_401003 sa_account_401004 sa_account_401005 sa_account_401008 '
                 'sa_account_400037',
    finance_costs='sa_account_430000 sa_account_400051 sa_account_400058 sa_account_400059 sa_account_400060 '
                  'sa_account_430500 sa_account_400062',
    impairment='sa_account_400035 sa_account_400068',
    other_expenses='sa_account_400053 sa_account_430800 sa_account_440000 sa_account_400036 sa_account_400038 '
                   'sa_account_400039 sa_account_400052 sa_account_400054 sa_account_400073 sa_account_400056 '
                   'sa_account_400088 sa_account_400057 sa_account_400069 sa_account_999002',
    zakat='sa_account_400072',
    income_tax='sa_account_400055',
    revenue='sa_account_500000 sa_account_500001 sa_account_500002 sa_account_500003 sa_account_500004 '
            'sa_account_500005 sa_account_500006 sa_account_500008',
    other_income='sa_account_510000 sa_account_500007 sa_account_500011 sa_account_510300 sa_account_500010 '
                 'sa_account_510500 sa_account_500013 sa_account_999001',
    finance_income='sa_account_520000 sa_account_520100 sa_account_500009',
)
# the suspense account of the bank journals: on the side of its balance
TEMPLATE_RULES['sa_account_160103'] = ('prepayments', 'other_payables')

# accounts added to a company keeping the chart 'sa', by the first digits of their code (longest first)
CODE_RULES = {
    '100': 'intangibles', '11': 'ppe', '1114': 'right_of_use', '1115': 'right_of_use', '12': 'inventories',
    '13': 'prepayments', '14': 'prepayments', '105': 'cash', '16': 'cash', '2001': 'lt_borrowings',
    '2109': 'zakat_tax_payable', '601': 'share_capital', '604': 'retained_earnings', '605': 'dividends',
    '400': 'cost_of_sales', '41': 'employee', '43': 'finance_costs', '50': 'revenue', '51': 'other_income',
    '52': 'finance_income',
}

TYPE_RULES = {
    # (rule, known): known = the type alone says where the account goes; else it is reported as unmapped
    'asset_receivable': ('trade_receivables', True),
    'asset_cash': ('cash', True),
    'asset_current': (('prepayments', 'other_payables'), False),
    'asset_non_current': ('other_nc_assets', False),
    'asset_prepayments': ('prepayments', True),
    'asset_fixed': ('ppe', False),
    'liability_payable': ('trade_payables', True),
    'liability_credit_card': ('st_borrowings', True),
    'liability_current': (('prepayments', 'other_payables'), False),
    'liability_non_current': ('other_nc_liab', False),
    'equity': ('other_reserves', False),
    'equity_unaffected': ('retained_earnings', True),
    'income': ('revenue', False),
    'income_other': ('other_income', False),
    'expense': ('other_expenses', False),
    'expense_other': ('other_expenses', False),
    'expense_depreciation': ('depreciation', True),
    'expense_direct_cost': ('cost_of_sales', False),
}
# receivables and payables that are not trade (non_trade on the account)
NON_TRADE_RULE = ('prepayments', 'other_payables')

# ---------------------------------------------------------------------------------------------------------------
# Lines of the statements. Rows: (kind, key, label key, level, extra)
#   'title': a heading; 'line': extra = the categories it adds up; 'total': extra = the lines it adds up.
# ---------------------------------------------------------------------------------------------------------------

LABELS = {
    # statement of financial position
    'assets': _lt("ASSETS"),
    'nca': _lt("Non-current assets"),
    'ppe': _lt("Property, plant and equipment"),
    'right_of_use': _lt("Right-of-use assets"),
    'investment_property': _lt("Investment property"),
    'intangibles': _lt("Intangible assets"),
    'goodwill': _lt("Goodwill"),
    'nc_investments': _lt("Investments"),
    'deferred_tax_assets': _lt("Deferred tax assets"),
    'other_nc_assets': _lt("Other non-current assets"),
    'total_nca': _lt("Total non-current assets"),
    'ca': _lt("Current assets"),
    'inventories': _lt("Inventories"),
    'trade_receivables': _lt("Trade receivables"),
    'prepayments': _lt("Prepayments and other receivables"),
    'c_investments': _lt("Short-term investments and deposits"),
    'cash': _lt("Cash and cash equivalents"),
    'total_ca': _lt("Total current assets"),
    'total_assets': _lt("TOTAL ASSETS"),
    'el': _lt("EQUITY AND LIABILITIES"),
    'equity': _lt("Equity"),
    'share_capital': _lt("Share capital"),
    'statutory_reserve': _lt("Statutory reserve"),
    'other_reserves': _lt("Other reserves"),
    'retained_earnings': _lt("Retained earnings"),
    'total_equity': _lt("Total equity"),
    'liabilities': _lt("Liabilities"),
    'ncl': _lt("Non-current liabilities"),
    'lt_borrowings': _lt("Borrowings"),
    'lt_lease': _lt("Lease liabilities"),
    'employee_benefits': _lt("Employee benefit obligations"),
    'deferred_tax_liab': _lt("Deferred tax liabilities"),
    'other_nc_liab': _lt("Other non-current liabilities"),
    'total_ncl': _lt("Total non-current liabilities"),
    'cl': _lt("Current liabilities"),
    'trade_payables': _lt("Trade payables"),
    'other_payables': _lt("Accrued expenses and other payables"),
    'contract_liab': _lt("Contract liabilities"),
    'st_borrowings': _lt("Borrowings"),
    'st_lease': _lt("Lease liabilities"),
    'st_provisions': _lt("Provisions"),
    'zakat_tax_payable': _lt("Zakat and income tax payable"),
    'total_cl': _lt("Total current liabilities"),
    'total_liab': _lt("Total liabilities"),
    'total_el': _lt("TOTAL EQUITY AND LIABILITIES"),
    # statement of profit or loss and other comprehensive income
    'revenue': _lt("Revenue"),
    'other_income': _lt("Other income"),
    'n_inventory_change': _lt("Changes in inventories"),
    'n_materials': _lt("Raw materials, goods and consumables used"),
    'employee': _lt("Employee benefits expense"),
    'depreciation': _lt("Depreciation and amortisation"),
    'impairment': _lt("Impairment losses on financial assets"),
    'other_expenses': _lt("Other expenses"),
    'f_cost_of_sales': _lt("Cost of revenue"),
    'f_gross_profit': _lt("Gross profit"),
    'f_selling': _lt("Selling and distribution expenses"),
    'f_admin': _lt("General and administrative expenses"),
    'operating_profit': _lt("Operating profit"),
    'finance_income': _lt("Finance income"),
    'finance_costs': _lt("Finance costs"),
    'pbzt': _lt("Profit before zakat and income tax"),
    'zakat': _lt("Zakat"),
    'income_tax': _lt("Income tax"),
    'profit': _lt("Profit for the year"),
    'oci': _lt("Other comprehensive income"),
    'oci_items': _lt("Items that will not be reclassified to profit or loss"),
    'oci_reclass': _lt("Items that may be reclassified subsequently to profit or loss"),
    'total_oci': _lt("Other comprehensive income for the year"),
    'tci': _lt("Total comprehensive income for the year"),
    # statement of cash flows
    'cf_operating': _lt("Cash flows from operating activities"),
    'cf_pbzt': _lt("Profit before zakat and income tax"),
    'cf_adjustments': _lt("Adjustments for:"),
    'cf_depreciation': _lt("Depreciation and amortisation"),
    'cf_finance_costs': _lt("Finance costs"),
    'cf_finance_income': _lt("Finance income"),
    'cf_oci': _lt("Other comprehensive income booked in the accounts"),
    'cf_before_wc': _lt("Operating cash flows before working capital changes"),
    'cf_wc': _lt("Changes in working capital:"),
    'cf_receivables': _lt("Trade receivables"),
    'cf_inventories': _lt("Inventories"),
    'cf_prepayments': _lt("Prepayments and other assets"),
    'cf_payables': _lt("Trade payables"),
    'cf_other_payables': _lt("Accrued expenses, contract liabilities and other liabilities"),
    'cf_employee_benefits': _lt("Employee benefit obligations"),
    'cf_generated': _lt("Cash generated from operations"),
    'cf_zakat_tax': _lt("Zakat and income tax paid"),
    'cf_net_operating': _lt("Net cash from operating activities"),
    'cf_investing': _lt("Cash flows from investing activities"),
    'cf_capex': _lt("Purchase of property, plant and equipment and intangible assets (net of disposals)"),
    'cf_investments': _lt("Investments and deposits (net)"),
    'cf_finance_received': _lt("Finance income received"),
    'cf_net_investing': _lt("Net cash used in investing activities"),
    'cf_financing': _lt("Cash flows from financing activities"),
    'cf_share_capital': _lt("Proceeds from share capital"),
    'cf_borrowings': _lt("Proceeds from / (repayment of) borrowings (net)"),
    'cf_lease': _lt("Payment of lease liabilities"),
    'cf_finance_paid': _lt("Finance costs paid"),
    'cf_dividends': _lt("Dividends paid and other movements in equity"),
    'cf_net_financing': _lt("Net cash from financing activities"),
    'cf_net_change': _lt("Net increase / (decrease) in cash and cash equivalents"),
    'cf_cash_start': _lt("Cash and cash equivalents at the beginning of the year"),
    'cf_cash_end': _lt("Cash and cash equivalents at the end of the year"),
    # statement of changes in equity
    'eq_opening': _lt("Balance at the beginning of the period"),
    'eq_profit': _lt("Profit for the period"),
    'eq_oci': _lt("Other comprehensive income"),
    'eq_tci': _lt("Total comprehensive income"),
    'eq_capital': _lt("Issue of share capital"),
    'eq_statutory': _lt("Transfer to statutory reserve"),
    'eq_dividends': _lt("Dividends"),
    'eq_other': _lt("Other movements"),
    'eq_closing': _lt("Balance at the end of the period"),
    'eq_col_share_capital': _lt("Share capital"),
    'eq_col_statutory_reserve': _lt("Statutory reserve"),
    'eq_col_other_reserves': _lt("Other reserves"),
    'eq_col_retained_earnings': _lt("Retained earnings"),
    'eq_col_total': _lt("Total equity"),
}


def _labelled(rows):
    """The rows with their label, by their label key (by their key when none is given)."""
    return [(row[0], row[1], LABELS[row[2] or row[1]]) + tuple(row[3:]) for row in rows]


def _lines(rows):
    return tuple(row[1] for row in rows if row[0] == 'line')


_NCA = [
    ('line', 'ppe', None, 2, ('ppe',)),
    ('line', 'right_of_use', None, 2, ('right_of_use',)),
    ('line', 'investment_property', None, 2, ('investment_property',)),
    ('line', 'intangibles', None, 2, ('intangibles',)),
    ('line', 'goodwill', None, 2, ('goodwill',)),
    ('line', 'nc_investments', None, 2, ('nc_investments',)),
    ('line', 'deferred_tax_assets', None, 2, ('deferred_tax_assets',)),
    ('line', 'other_nc_assets', None, 2, ('other_nc_assets',)),
]
_CA = [
    ('line', 'inventories', None, 2, ('inventories',)),
    ('line', 'trade_receivables', None, 2, ('trade_receivables',)),
    ('line', 'prepayments', None, 2, ('prepayments',)),
    ('line', 'c_investments', None, 2, ('c_investments',)),
    ('line', 'cash', None, 2, ('cash',)),
]
_EQUITY = [
    ('line', 'share_capital', None, 2, ('share_capital',)),
    ('line', 'statutory_reserve', None, 2, ('statutory_reserve',)),
    ('line', 'other_reserves', None, 2, ('other_reserves',)),
    ('line', 'retained_earnings', None, 2, ('retained_earnings', 'dividends')),
]
_NCL = [
    ('line', 'lt_borrowings', None, 2, ('lt_borrowings',)),
    ('line', 'lt_lease', None, 2, ('lt_lease',)),
    ('line', 'employee_benefits', None, 2, ('employee_benefits',)),
    ('line', 'deferred_tax_liab', None, 2, ('deferred_tax_liab',)),
    ('line', 'other_nc_liab', None, 2, ('other_nc_liab',)),
]
_CL = [
    ('line', 'trade_payables', None, 2, ('trade_payables',)),
    ('line', 'other_payables', None, 2, ('other_payables',)),
    ('line', 'contract_liab', None, 2, ('contract_liab',)),
    ('line', 'st_borrowings', 'st_borrowings', 2, ('st_borrowings',)),
    ('line', 'st_lease', 'st_lease', 2, ('st_lease',)),
    ('line', 'st_provisions', None, 2, ('st_provisions',)),
    ('line', 'zakat_tax_payable', None, 2, ('zakat_tax_payable',)),
]
FINANCIAL_POSITION = _labelled(
    [('title', 'assets', None, 0, None), ('title', 'nca', None, 1, None)] + _NCA
    + [('total', 'total_nca', None, 1, _lines(_NCA)), ('title', 'ca', None, 1, None)] + _CA
    + [('total', 'total_ca', None, 1, _lines(_CA)),
       ('total', 'total_assets', None, 0, _lines(_NCA) + _lines(_CA)),
       ('title', 'el', None, 0, None), ('title', 'equity', None, 1, None)] + _EQUITY
    + [('total', 'total_equity', None, 1, _lines(_EQUITY)),
       ('title', 'liabilities', None, 1, None), ('title', 'ncl', None, 1, None)] + _NCL
    + [('total', 'total_ncl', None, 1, _lines(_NCL)), ('title', 'cl', None, 1, None)] + _CL
    + [('total', 'total_cl', None, 1, _lines(_CL)),
       ('total', 'total_liab', None, 1, _lines(_NCL) + _lines(_CL)),
       ('total', 'total_el', None, 0, _lines(_EQUITY) + _lines(_NCL) + _lines(_CL))])
FINANCIAL_POSITION_ASSET_LINES = {row[1] for row in FINANCIAL_POSITION
                                  if row[0] == 'line' and set(row[4]) <= set(ASSET_CATEGORIES)}

# Statement of profit or loss. 'line': extra = (categories, sign): 1 for income (a credit printed positive), -1
# for an expense; 'total': extra = [(sign, line or total)].
_RESULT = [
    ('line', 'finance_income', None, 0, (('finance_income',), 1)),
    ('line', 'finance_costs', None, 0, (('finance_costs',), -1)),
    ('total', 'pbzt', None, 0, [(1, 'operating_profit'), (1, 'finance_income'), (-1, 'finance_costs')]),
    ('line', 'zakat', None, 1, (('zakat',), -1)),
    ('line', 'income_tax', None, 1, (('income_tax',), -1)),
    ('total', 'profit', None, 0, [(1, 'pbzt'), (-1, 'zakat'), (-1, 'income_tax')]),
    ('title', 'oci', None, 0, None),
    ('line', 'oci_items', None, 1, (('oci_items',), 1)),
    ('line', 'oci_reclass', None, 1, (('oci_reclass',), 1)),
    ('total', 'total_oci', None, 1, [(1, 'oci_items'), (1, 'oci_reclass')]),
    ('total', 'tci', None, 0, [(1, 'profit'), (1, 'total_oci')]),
]
PROFIT_LOSS_NATURE = _labelled([
    ('line', 'revenue', None, 0, (('revenue',), 1)),
    ('line', 'other_income', None, 0, (('other_income',), 1)),
    ('line', 'inventory_change', 'n_inventory_change', 0, (('inventory_change',), -1)),
    ('line', 'materials', 'n_materials', 0, (('cost_of_sales', 'materials'), -1)),
    ('line', 'employee', None, 0, (('employee',), -1)),
    ('line', 'depreciation', None, 0, (('depreciation',), -1)),
    ('line', 'impairment', None, 0, (('impairment',), -1)),
    ('line', 'other_expenses', None, 0, (('other_expenses', 'selling', 'admin'), -1)),
    ('total', 'operating_profit', None, 0, [(1, 'revenue'), (1, 'other_income'), (-1, 'inventory_change'),
                                            (-1, 'materials'), (-1, 'employee'), (-1, 'depreciation'),
                                            (-1, 'impairment'), (-1, 'other_expenses')]),
] + _RESULT)
PROFIT_LOSS_FUNCTION = _labelled([
    ('line', 'revenue', None, 0, (('revenue',), 1)),
    ('line', 'cost_of_sales', 'f_cost_of_sales', 0, (('cost_of_sales', 'materials', 'inventory_change'), -1)),
    ('total', 'gross_profit', 'f_gross_profit', 0, [(1, 'revenue'), (-1, 'cost_of_sales')]),
    ('line', 'selling', 'f_selling', 0, (('selling',), -1)),
    ('line', 'admin', 'f_admin', 0, (('admin', 'employee', 'depreciation', 'other_expenses'), -1)),
    ('line', 'impairment', None, 0, (('impairment',), -1)),
    ('line', 'other_income', None, 0, (('other_income',), 1)),
    ('total', 'operating_profit', None, 0, [(1, 'gross_profit'), (-1, 'selling'), (-1, 'admin'),
                                            (-1, 'impairment'), (1, 'other_income')]),
] + _RESULT)
PROFIT_LOSS = {'nature': PROFIT_LOSS_NATURE, 'function': PROFIT_LOSS_FUNCTION}

# Statement of cash flows, indirect method. 'line': extra = (kind, categories): 'pl' (the balance of the income
# or expense categories, with the sign of a cash inflow), 'bs' (the change of the balance sheet categories, as
# cash: an asset that grows uses cash, a liability that grows brings it), or a computed line; 'total': extra =
# [lines and totals].
_FIXED_ASSETS = ('ppe', 'right_of_use', 'intangibles', 'goodwill')
CASH_FLOW = _labelled([
    ('title', 'cf_operating', None, 0, None),
    ('line', 'cf_pbzt', None, 1, ('pbzt', ())),
    ('title', 'cf_adjustments', None, 1, None),
    ('line', 'cf_depreciation', None, 2, ('pl', ('depreciation',))),
    ('line', 'cf_finance_costs', None, 2, ('pl', ('finance_costs',))),
    ('line', 'cf_finance_income', None, 2, ('pl', ('finance_income',))),
    ('line', 'cf_oci', None, 2, ('received', OCI)),
    ('total', 'cf_before_wc', None, 1, ['cf_pbzt', 'cf_depreciation', 'cf_finance_costs', 'cf_finance_income',
                                        'cf_oci']),
    ('title', 'cf_wc', None, 1, None),
    ('line', 'cf_receivables', None, 2, ('bs', ('trade_receivables',))),
    ('line', 'cf_inventories', None, 2, ('bs', ('inventories',))),
    ('line', 'cf_prepayments', None, 2, ('bs', ('prepayments', 'other_nc_assets'))),
    ('line', 'cf_payables', None, 2, ('bs', ('trade_payables',))),
    ('line', 'cf_other_payables', None, 2, ('bs', ('other_payables', 'contract_liab', 'st_provisions',
                                                   'other_nc_liab'))),
    ('line', 'cf_employee_benefits', None, 2, ('bs', ('employee_benefits',))),
    ('total', 'cf_generated', None, 1, ['cf_before_wc', 'cf_receivables', 'cf_inventories', 'cf_prepayments',
                                        'cf_payables', 'cf_other_payables', 'cf_employee_benefits']),
    ('line', 'cf_zakat_tax', None, 1, ('taxes', ('zakat', 'income_tax', 'zakat_tax_payable', 'deferred_tax_assets',
                                                 'deferred_tax_liab'))),
    ('total', 'cf_net_operating', None, 0, ['cf_generated', 'cf_zakat_tax']),
    ('title', 'cf_investing', None, 0, None),
    ('line', 'cf_capex', None, 1, ('capex', _FIXED_ASSETS + ('depreciation',))),
    ('line', 'cf_investments', None, 1, ('bs', ('investment_property', 'nc_investments', 'c_investments'))),
    ('line', 'cf_finance_received', None, 1, ('received', ('finance_income',))),
    ('total', 'cf_net_investing', None, 0, ['cf_capex', 'cf_investments', 'cf_finance_received']),
    ('title', 'cf_financing', None, 0, None),
    ('line', 'cf_share_capital', None, 1, ('bs', ('share_capital',))),
    ('line', 'cf_borrowings', None, 1, ('bs', ('lt_borrowings', 'st_borrowings'))),
    ('line', 'cf_lease', None, 1, ('bs', ('lt_lease', 'st_lease'))),
    ('line', 'cf_finance_paid', None, 1, ('received', ('finance_costs',))),
    ('line', 'cf_dividends', None, 1, ('bs', ('statutory_reserve', 'other_reserves', 'retained_earnings',
                                              'dividends'))),
    ('total', 'cf_net_financing', None, 0, ['cf_share_capital', 'cf_borrowings', 'cf_lease', 'cf_finance_paid',
                                            'cf_dividends']),
    ('total', 'cf_net_change', None, 0, ['cf_net_operating', 'cf_net_investing', 'cf_net_financing']),
    ('line', 'cf_cash_start', None, 0, ('cash_start', ('cash',))),
    ('total', 'cf_cash_end', None, 0, ['cf_net_change', 'cf_cash_start']),
])

# Statement of changes in equity: the columns and the categories behind each
EQUITY_COLUMNS = (
    ('share_capital', ('share_capital',)),
    ('statutory_reserve', ('statutory_reserve',)),
    ('other_reserves', ('other_reserves',)),
    ('retained_earnings', ('retained_earnings', 'dividends')),
)
EQUITY_ROWS = ('eq_opening', 'eq_profit', 'eq_oci', 'eq_tci', 'eq_capital', 'eq_statutory', 'eq_dividends',
               'eq_other', 'eq_closing')


def category_side(rule, balance):
    """The category of a balance (debit - credit) under ``rule``: a category, or (debit, credit) categories; a
    category that changes side with its balance (SIDES) moves to its other side."""
    if isinstance(rule, tuple):
        return rule[0] if balance >= 0 else rule[1]
    if rule in SIDES:
        return SIDES[rule][0] if balance >= 0 else SIDES[rule][1]
    return rule
