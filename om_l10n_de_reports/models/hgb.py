"""The German financial statements of the Handelsgesetzbuch as data: the items of the balance sheet (§ 266 HGB)
and of the income statement (§ 275 HGB, nature of expense and cost of sales method), which account tag of the
German localization each item takes, and how the items are grouped for each size of company (§§ 266, 267,
267a, 275 (5), 276 HGB).

Nothing here reads the database: the reports give the balances, these tables say where they go.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the charts of accounts of l10n_de
GERMAN_CHARTS = ('de_skr03', 'de_skr04')

# the prefixes of the xml ids of the HGB tags of l10n_de: 'tag_de_asset_bs_B_II_1' -> balance sheet item
# 'B_II_1' on the assets side; 'tag_de_pl_08_1' -> income statement item '08_1'
ASSET_TAG = 'tag_de_asset_bs_'
LIABILITY_TAG = 'tag_de_liabilities_bs_'
PL_TAG = 'tag_de_pl_'

# the sizes of company (§§ 267, 267a HGB) and how deep the balance sheet goes for each: 3 = letters, Roman and
# Arabic numerals (§ 266 (1) sentence 2), 2 = letters and Roman numerals (small, sentence 3), 1 = letters only
# (micro, sentence 4)
SIZES = ('large', 'medium', 'small', 'micro')
BALANCE_DEPTH = {'large': 3, 'medium': 3, 'small': 2, 'micro': 1}

LABELS = {
    # balance sheet, assets (§ 266 (2) HGB)
    'assets': _lt("Assets"),
    'A': _lt("A. Fixed assets"),
    'A_I': _lt("I. Intangible assets"),
    'A_I_1': _lt("1. Self-created industrial property rights and similar rights and assets"),
    'A_I_2': _lt("2. Purchased concessions, industrial property rights and similar rights and assets, and "
                 "licences in such rights and assets"),
    'A_I_3': _lt("3. Goodwill"),
    'A_I_4': _lt("4. Advance payments"),
    'A_II': _lt("II. Tangible assets"),
    'A_II_1': _lt("1. Land, land rights and buildings, including buildings on third-party land"),
    'A_II_2': _lt("2. Technical equipment and machinery"),
    'A_II_3': _lt("3. Other equipment, operating and office equipment"),
    'A_II_4': _lt("4. Advance payments and assets under construction"),
    'A_III': _lt("III. Financial assets"),
    'A_III_1': _lt("1. Shares in affiliated companies"),
    'A_III_2': _lt("2. Loans to affiliated companies"),
    'A_III_3': _lt("3. Participations"),
    'A_III_4': _lt("4. Loans to companies in which participations are held"),
    'A_III_5': _lt("5. Securities held as fixed assets"),
    'A_III_6': _lt("6. Other loans"),
    'B': _lt("B. Current assets"),
    'B_I': _lt("I. Inventories"),
    'B_I_1': _lt("1. Raw materials and supplies"),
    'B_I_2': _lt("2. Work in progress"),
    'B_I_3': _lt("3. Finished goods and merchandise"),
    'B_I_4': _lt("4. Advance payments"),
    'B_II': _lt("II. Receivables and other assets"),
    'B_II_1': _lt("1. Trade receivables"),
    'B_II_2': _lt("2. Receivables from affiliated companies"),
    'B_II_3': _lt("3. Receivables from companies in which participations are held"),
    'B_II_4': _lt("4. Other assets"),
    'B_III': _lt("III. Securities"),
    'B_III_1': _lt("1. Shares in affiliated companies"),
    'B_III_2': _lt("2. Other securities"),
    'B_IV': _lt("IV. Cash in hand, central bank balances, bank balances and cheques"),
    'C': _lt("C. Prepaid expenses"),
    'D': _lt("D. Deferred tax assets"),
    'E': _lt("E. Excess of plan assets over pension liabilities"),
    'total_assets': _lt("Total assets"),
    # balance sheet, equity and liabilities (§ 266 (3) HGB)
    'liabilities': _lt("Equity and liabilities"),
    'P_A': _lt("A. Equity"),
    'P_A_I': _lt("I. Subscribed capital"),
    'P_A_II': _lt("II. Capital reserve"),
    'P_A_III': _lt("III. Revenue reserves"),
    'P_A_III_1': _lt("1. Legal reserve"),
    'P_A_III_2': _lt("2. Reserve for shares in a controlling or majority-owning company"),
    'P_A_III_3': _lt("3. Statutory reserves"),
    'P_A_III_4': _lt("4. Other revenue reserves"),
    'P_A_IV': _lt("IV. Profit or loss carried forward"),
    'P_A_V': _lt("V. Net income or net loss for the year"),
    'P_B': _lt("B. Provisions"),
    'P_B_1': _lt("1. Provisions for pensions and similar obligations"),
    'P_B_2': _lt("2. Tax provisions"),
    'P_B_3': _lt("3. Other provisions"),
    'P_C': _lt("C. Liabilities"),
    'P_C_1': _lt("1. Bonds, of which convertible"),
    'P_C_2': _lt("2. Liabilities to banks"),
    'P_C_3': _lt("3. Advance payments received on orders"),
    'P_C_4': _lt("4. Trade payables"),
    'P_C_5': _lt("5. Liabilities on bills of exchange accepted and drawn"),
    'P_C_6': _lt("6. Liabilities to affiliated companies"),
    'P_C_7': _lt("7. Liabilities to companies in which participations are held"),
    'P_C_8': _lt("8. Other liabilities, of which taxes, of which relating to social security"),
    'P_D': _lt("D. Deferred income"),
    'P_E': _lt("E. Deferred tax liabilities"),
    'total_liabilities': _lt("Total equity and liabilities"),
    # income statement, nature of expense method (§ 275 (2) HGB)
    'g01': _lt("1. Revenue"),
    'g02': _lt("2. Increase or decrease in finished goods and work in progress"),
    'g03': _lt("3. Other own work capitalised"),
    'g04': _lt("4. Other operating income"),
    'g05': _lt("5. Cost of materials"),
    'g06': _lt("6. Personnel expenses"),
    'g07': _lt("7. Depreciation and amortisation"),
    'g08': _lt("8. Other operating expenses"),
    'g08_1': _lt("Premises costs"),
    'g08_2': _lt("Insurance, contributions and levies"),
    'g08_3': _lt("Repairs and maintenance"),
    'g08_4': _lt("Vehicle costs"),
    'g08_5': _lt("Advertising and travel expenses"),
    'g08_6': _lt("Costs of goods delivery"),
    'g08_7': _lt("Miscellaneous operating costs"),
    'g09': _lt("9. Income from participations"),
    'g10': _lt("10. Income from other securities and loans held as financial assets"),
    'g11': _lt("11. Other interest and similar income"),
    'g12': _lt("12. Write-downs of financial assets and of securities held as current assets"),
    'g13': _lt("13. Interest and similar expenses"),
    'g14': _lt("14. Taxes on income"),
    'g15': _lt("15. Result after taxes"),
    'g16': _lt("16. Other taxes"),
    'g17': _lt("17. Net income or net loss for the year"),
    'gross_result': _lt("Gross result (§ 276 HGB)"),
    # income statement, cost of sales method (§ 275 (3) HGB)
    'u01': _lt("1. Revenue"),
    'u02': _lt("2. Cost of sales"),
    'u03': _lt("3. Gross profit on sales"),
    'u04': _lt("4. Selling expenses"),
    'u05': _lt("5. General administrative expenses"),
    'u06': _lt("6. Other operating income"),
    'u07': _lt("7. Other operating expenses"),
    'u08': _lt("8. Income from participations"),
    'u09': _lt("9. Income from other securities and loans held as financial assets"),
    'u10': _lt("10. Other interest and similar income"),
    'u11': _lt("11. Write-downs of financial assets and of securities held as current assets"),
    'u12': _lt("12. Interest and similar expenses"),
    'u13': _lt("13. Taxes on income"),
    'u14': _lt("14. Result after taxes"),
    'u15': _lt("15. Other taxes"),
    'u16': _lt("16. Net income or net loss for the year"),
    # income statement of a micro company (§ 275 (5) HGB)
    'm1': _lt("1. Revenue"),
    'm2': _lt("2. Other income"),
    'm3': _lt("3. Cost of materials"),
    'm4': _lt("4. Personnel expenses"),
    'm5': _lt("5. Depreciation and amortisation"),
    'm6': _lt("6. Other expenses"),
    'm7': _lt("7. Taxes"),
    'm8': _lt("8. Net income or net loss for the year"),
}

# ---------------------------------------------------------------------------------------------------------------
# Balance sheet (§ 266 HGB): (key, children); a key without children is an item that takes accounts. The keys of
# the equity and liabilities side start with 'P_' (their tags with tag_de_liabilities_bs_).
# ---------------------------------------------------------------------------------------------------------------

ASSETS = [
    ('A', [
        ('A_I', [('A_I_1', []), ('A_I_2', []), ('A_I_3', []), ('A_I_4', [])]),
        ('A_II', [('A_II_1', []), ('A_II_2', []), ('A_II_3', []), ('A_II_4', [])]),
        ('A_III', [('A_III_1', []), ('A_III_2', []), ('A_III_3', []), ('A_III_4', []), ('A_III_5', []),
                   ('A_III_6', [])]),
    ]),
    ('B', [
        ('B_I', [('B_I_1', []), ('B_I_2', []), ('B_I_3', []), ('B_I_4', [])]),
        ('B_II', [('B_II_1', []), ('B_II_2', []), ('B_II_3', []), ('B_II_4', [])]),
        ('B_III', [('B_III_1', []), ('B_III_2', [])]),
        ('B_IV', []),
    ]),
    ('C', []),
    ('D', []),
    ('E', []),
]

LIABILITIES = [
    ('P_A', [
        ('P_A_I', []),
        ('P_A_II', []),
        ('P_A_III', [('P_A_III_1', []), ('P_A_III_2', []), ('P_A_III_3', []), ('P_A_III_4', [])]),
        ('P_A_IV', []),
        ('P_A_V', []),
    ]),
    ('P_B', [('P_B_1', []), ('P_B_2', []), ('P_B_3', [])]),
    ('P_C', [('P_C_1', []), ('P_C_2', []), ('P_C_3', []), ('P_C_4', []), ('P_C_5', []), ('P_C_6', []),
             ('P_C_7', []), ('P_C_8', [])]),
    ('P_D', []),
    ('P_E', []),
]


def _items(tree):
    for key, children in tree:
        if children:
            yield from _items(children)
        else:
            yield key


ASSET_ITEMS = tuple(_items(ASSETS))
LIABILITY_ITEMS = tuple(_items(LIABILITIES))

# an account on the wrong side for its balance goes to the other side, as the subsidiary ledger shows it: a
# customer in credit and a VAT account in credit are other liabilities, a supplier in debit an other asset, a
# bank account in overdraft a liability to banks (§ 246 (2) HGB: assets and liabilities are not offset)
SWITCH_ASSET = {'B_II_1': 'P_C_8', 'B_II_2': 'P_C_6', 'B_II_3': 'P_C_7', 'B_II_4': 'P_C_8', 'B_IV': 'P_C_2'}
SWITCH_LIABILITY = {'P_C_4': 'B_II_4', 'P_C_6': 'B_II_2', 'P_C_7': 'B_II_3', 'P_C_8': 'B_II_4'}

# an account without an HGB tag of l10n_de, placed by its type when no account with a lower code carries a tag
TYPE_ITEMS = {
    'asset_receivable': 'B_II_1',
    'asset_cash': 'B_IV',
    'asset_current': 'B_II_4',
    'asset_prepayments': 'C',
    'asset_non_current': 'A_III_6',
    'asset_fixed': 'A_II_3',
    'liability_payable': 'P_C_4',
    'liability_credit_card': 'P_C_2',
    'liability_current': 'P_C_8',
    'liability_non_current': 'P_C_8',
    'equity': 'P_A_IV',
    'equity_retained': 'P_A_IV',
}


def balance_rows(depth):
    """The rows of the balance sheet for a depth of § 266 (1) HGB: [(kind, key, level, items)].

    kind 'title' (the side), 'group' (a heading with the total of its items), 'line' (an item taking accounts:
    ``items`` the items of § 266 it adds up, more than one when the depth folds the lower items into it),
    'total' (the total of a side).
    """
    rows = []

    def walk(tree, level):
        for key, children in tree:
            items = tuple(_items([(key, children)]))
            if children and level < depth:
                rows.append(('group', key, level, items))
                walk(children, level + 1)
            else:
                rows.append(('line', key, level, items))

    rows.append(('title', 'assets', 0, ASSET_ITEMS))
    walk(ASSETS, 1)
    rows.append(('total', 'total_assets', 0, ASSET_ITEMS))
    rows.append(('title', 'liabilities', 0, LIABILITY_ITEMS))
    walk(LIABILITIES, 1)
    rows.append(('total', 'total_liabilities', 0, LIABILITY_ITEMS))
    return rows


# ---------------------------------------------------------------------------------------------------------------
# Income statement (§ 275 HGB). An item of the tags is '01' ... '15' (with '08_1' ... '08_7'); the sign says how
# it adds to the result: +1 income, -1 expense (shown as a positive amount when it is an expense).
# ---------------------------------------------------------------------------------------------------------------

PL_TAGS = ('01', '02', '03', '04', '05', '06', '07', '08_1', '08_2', '08_3', '08_4', '08_5', '08_6', '08_7',
           '09', '10', '11', '12', '13', '14', '15')

# an income or expense account without an HGB tag, by its type
PL_TYPE_ITEMS = {
    'income': '04',
    'income_other': '04',
    'expense': '08_7',
    'expense_depreciation': '07',
    'expense_direct_cost': '05',
}

# the operating expenses the cost of sales method spreads over the functions (items 2, 3 and 5 to 8 of the
# nature of expense method)
OPERATING_TAGS = ('02', '03', '05', '06', '07', '08_1', '08_2', '08_3', '08_4', '08_5', '08_6', '08_7')
FUNCTIONS = ('cost_of_sales', 'selling', 'administration', 'other')
# the function of an operating expense without a mapping, by its tag
DEFAULT_FUNCTIONS = {
    '02': 'cost_of_sales', '03': 'cost_of_sales', '05': 'cost_of_sales', '06': 'administration',
    '07': 'administration', '08_1': 'administration', '08_2': 'administration', '08_3': 'administration',
    '08_4': 'administration', '08_5': 'selling', '08_6': 'selling', '08_7': 'administration',
}

# (kind, key, level, sign, sources): kind 'line' (sources: tags, or functions 'f:<function>' for the cost of
# sales method), 'total' (sources: the keys added up, each with its sign), 'group' (a line with the sum of its
# sub-lines: sources the sub-lines)
NATURE = [
    ('line', 'g01', 0, 1, ('01',)),
    ('line', 'g02', 0, 1, ('02',)),
    ('line', 'g03', 0, 1, ('03',)),
    ('line', 'g04', 0, 1, ('04',)),
    ('line', 'g05', 0, -1, ('05',)),
    ('line', 'g06', 0, -1, ('06',)),
    ('line', 'g07', 0, -1, ('07',)),
    ('group', 'g08', 0, -1, ('g08_1', 'g08_2', 'g08_3', 'g08_4', 'g08_5', 'g08_6', 'g08_7')),
    ('line', 'g08_1', 1, -1, ('08_1',)),
    ('line', 'g08_2', 1, -1, ('08_2',)),
    ('line', 'g08_3', 1, -1, ('08_3',)),
    ('line', 'g08_4', 1, -1, ('08_4',)),
    ('line', 'g08_5', 1, -1, ('08_5',)),
    ('line', 'g08_6', 1, -1, ('08_6',)),
    ('line', 'g08_7', 1, -1, ('08_7',)),
    ('line', 'g09', 0, 1, ('09',)),
    ('line', 'g10', 0, 1, ('10',)),
    ('line', 'g11', 0, 1, ('11',)),
    ('line', 'g12', 0, -1, ('12',)),
    ('line', 'g13', 0, -1, ('13',)),
    ('line', 'g14', 0, -1, ('14',)),
    ('total', 'g15', 0, 1, ((1, 'g01'), (1, 'g02'), (1, 'g03'), (1, 'g04'), (-1, 'g05'), (-1, 'g06'),
                            (-1, 'g07'), (-1, 'g08'), (1, 'g09'), (1, 'g10'), (1, 'g11'), (-1, 'g12'),
                            (-1, 'g13'), (-1, 'g14'))),
    ('line', 'g16', 0, -1, ('15',)),
    ('total', 'g17', 0, 1, ((1, 'g15'), (-1, 'g16'))),
]

# small and medium-sized companies may show items 1 to 5 as one item, the gross result (§ 276 HGB)
NATURE_GROSS = [('line', 'gross_result', 0, 1, ('01', '02', '03', '04', '05'))] + [
    row for row in NATURE if row[1] not in ('g01', 'g02', 'g03', 'g04', 'g05', 'g15', 'g16', 'g17')] + [
    ('total', 'g15', 0, 1, ((1, 'gross_result'), (-1, 'g06'), (-1, 'g07'), (-1, 'g08'), (1, 'g09'), (1, 'g10'),
                            (1, 'g11'), (-1, 'g12'), (-1, 'g13'), (-1, 'g14'))),
    ('line', 'g16', 0, -1, ('15',)),
    ('total', 'g17', 0, 1, ((1, 'g15'), (-1, 'g16'))),
]

COST_OF_SALES = [
    ('line', 'u01', 0, 1, ('01',)),
    ('line', 'u02', 0, -1, ('f:cost_of_sales',)),
    ('total', 'u03', 0, 1, ((1, 'u01'), (-1, 'u02'))),
    ('line', 'u04', 0, -1, ('f:selling',)),
    ('line', 'u05', 0, -1, ('f:administration',)),
    ('line', 'u06', 0, 1, ('04',)),
    ('line', 'u07', 0, -1, ('f:other',)),
    ('line', 'u08', 0, 1, ('09',)),
    ('line', 'u09', 0, 1, ('10',)),
    ('line', 'u10', 0, 1, ('11',)),
    ('line', 'u11', 0, -1, ('12',)),
    ('line', 'u12', 0, -1, ('13',)),
    ('line', 'u13', 0, -1, ('14',)),
    ('total', 'u14', 0, 1, ((1, 'u03'), (-1, 'u04'), (-1, 'u05'), (1, 'u06'), (-1, 'u07'), (1, 'u08'),
                            (1, 'u09'), (1, 'u10'), (-1, 'u11'), (-1, 'u12'), (-1, 'u13'))),
    ('line', 'u15', 0, -1, ('15',)),
    ('total', 'u16', 0, 1, ((1, 'u14'), (-1, 'u15'))),
]

# § 276 HGB for the cost of sales method: items 1 to 3 and 6 as the gross result
COST_OF_SALES_GROSS = [
    ('line', 'gross_result', 0, 1, ('01', 'f:cost_of_sales', '04')),
    ('line', 'u04', 0, -1, ('f:selling',)),
    ('line', 'u05', 0, -1, ('f:administration',)),
    ('line', 'u07', 0, -1, ('f:other',)),
    ('line', 'u08', 0, 1, ('09',)),
    ('line', 'u09', 0, 1, ('10',)),
    ('line', 'u10', 0, 1, ('11',)),
    ('line', 'u11', 0, -1, ('12',)),
    ('line', 'u12', 0, -1, ('13',)),
    ('line', 'u13', 0, -1, ('14',)),
    ('total', 'u14', 0, 1, ((1, 'gross_result'), (-1, 'u04'), (-1, 'u05'), (-1, 'u07'), (1, 'u08'),
                            (1, 'u09'), (1, 'u10'), (-1, 'u11'), (-1, 'u12'), (-1, 'u13'))),
    ('line', 'u15', 0, -1, ('15',)),
    ('total', 'u16', 0, 1, ((1, 'u14'), (-1, 'u15'))),
]

# micro companies (§ 275 (5) HGB): eight items
MICRO = [
    ('line', 'm1', 0, 1, ('01',)),
    ('line', 'm2', 0, 1, ('02', '03', '04', '09', '10', '11')),
    ('line', 'm3', 0, -1, ('05',)),
    ('line', 'm4', 0, -1, ('06',)),
    ('line', 'm5', 0, -1, ('07', '12')),
    ('line', 'm6', 0, -1, ('08_1', '08_2', '08_3', '08_4', '08_5', '08_6', '08_7', '13')),
    ('line', 'm7', 0, -1, ('14', '15')),
    ('total', 'm8', 0, 1, ((1, 'm1'), (1, 'm2'), (-1, 'm3'), (-1, 'm4'), (-1, 'm5'), (-1, 'm6'), (-1, 'm7'))),
]


def income_rows(method, size, gross_result):
    """The rows of the income statement for a method ('nature' or 'cost_of_sales'), a size of company and the
    gross result of § 276 HGB (small and medium-sized companies only)."""
    if size == 'micro':
        return MICRO
    gross = gross_result and size in ('small', 'medium')
    if method == 'cost_of_sales':
        return COST_OF_SALES_GROSS if gross else COST_OF_SALES
    rows = NATURE_GROSS if gross else NATURE
    if size == 'small':
        # the breakdown of the other operating expenses is no item of § 275: shown for the larger sizes only
        rows = [('line', row[1], row[2], row[3], tuple(source for sub in row[4] for source in
                                                      next(r[4] for r in NATURE if r[1] == sub)))
                if row[0] == 'group' else row for row in rows if not (row[0] == 'line' and row[2] == 1)]
    return rows
