"""The financial statements of the revised SYSCOHADA (Uniform Act on accounting law and financial reporting,
normal system) as data: the lines of the Bilan, of the Compte de resultat and of the Tableau des flux de
tresorerie with their reference (REF) and note, which accounts each line takes by the prefix of their code,
and the line of the cash flow statement each balance sheet line feeds.

Nothing here reads the database: the reports give the balances, these tables say where they go.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the SYSCOHADA charts of l10n_syscohada and of the country localizations built on it
OHADA_CHARTS = ('syscohada', 'bj', 'bf', 'cm', 'cf', 'km', 'cg', 'ci', 'ga', 'gn', 'gw', 'gq', 'ml', 'ne', 'cd',
                'sn', 'td', 'tg')


def is_syscebnl(chart):
    """Whether ``chart`` is a chart of the non-profit entities (SYSCEBNL)."""
    return chart == 'syscebnl' or (chart or '').endswith('_syscebnl')


# the receivable and payable accounts are read partner by partner: a customer in credit is an advance received,
# a supplier in debit an advance paid
PARTNER_PREFIXES = ('40', '41')

# the labels of the lines, by key (the key of a line of the model statements is its REF)
LABELS = {
    # Bilan - assets
    'h_assets': _lt("ASSETS"),
    'AD': _lt("INTANGIBLE ASSETS"),
    'AE': _lt("Development and prospecting costs"),
    'AF': _lt("Patents, licences, software and similar rights"),
    'AG': _lt("Goodwill and leasehold rights"),
    'AH': _lt("Other intangible assets"),
    'AI': _lt("PROPERTY, PLANT AND EQUIPMENT"),
    'AJ': _lt("Land"),
    'AK': _lt("Buildings"),
    'AL': _lt("Fittings, fixtures and installations"),
    'AM': _lt("Equipment, furniture and biological assets"),
    'AN': _lt("Transport equipment"),
    'AP': _lt("ADVANCES AND DOWN PAYMENTS ON FIXED ASSETS"),
    'AQ': _lt("FINANCIAL ASSETS"),
    'AR': _lt("Equity investments"),
    'AS': _lt("Other financial assets"),
    'AZ': _lt("TOTAL FIXED ASSETS"),
    'BA': _lt("CURRENT ASSETS OUTSIDE ORDINARY ACTIVITIES (HAO)"),
    'BB': _lt("INVENTORIES AND WORK IN PROGRESS"),
    'BG': _lt("RECEIVABLES AND SIMILAR ITEMS"),
    'BH': _lt("Suppliers, advances paid"),
    'BI': _lt("Customers"),
    'BJ': _lt("Other receivables"),
    'BK': _lt("TOTAL CURRENT ASSETS"),
    'BQ': _lt("Marketable securities"),
    'BR': _lt("Items for collection"),
    'BS': _lt("Banks, postal cheques, cash and similar"),
    'BT': _lt("TOTAL CASH - ASSETS"),
    'BU': _lt("Translation difference - assets"),
    'BZ': _lt("TOTAL ASSETS"),
    # Bilan - equity and liabilities
    'h_liabilities': _lt("EQUITY AND LIABILITIES"),
    'CA': _lt("Share capital"),
    'CB': _lt("Shareholders, uncalled capital (-)"),
    'CD': _lt("Share premiums"),
    'CE': _lt("Revaluation differences"),
    'CF': _lt("Non-distributable reserves"),
    'CG': _lt("Free reserves"),
    'CH': _lt("Retained earnings (+ or -)"),
    'CJ': _lt("Net profit or loss for the year (profit + or loss -)"),
    'CL': _lt("Investment grants"),
    'CM': _lt("Regulated provisions"),
    'CP': _lt("TOTAL EQUITY AND SIMILAR RESOURCES"),
    'DA': _lt("Borrowings and sundry financial debts"),
    'DB': _lt("Lease liabilities"),
    'DC': _lt("Provisions for risks and charges"),
    'DD': _lt("TOTAL FINANCIAL DEBTS AND SIMILAR RESOURCES"),
    'DF': _lt("TOTAL STABLE RESOURCES"),
    'DH': _lt("Current liabilities outside ordinary activities (HAO)"),
    'DI': _lt("Customers, advances received"),
    'DJ': _lt("Trade payables"),
    'DK': _lt("Tax and social security liabilities"),
    'DM': _lt("Other liabilities"),
    'DN': _lt("Short-term provisions for risks"),
    'DP': _lt("TOTAL CURRENT LIABILITIES"),
    'DQ': _lt("Banks, discount credits"),
    'DR': _lt("Banks, financial institutions and short-term credits"),
    'DT': _lt("TOTAL CASH - LIABILITIES"),
    'DV': _lt("Translation difference - liabilities"),
    'DZ': _lt("TOTAL EQUITY AND LIABILITIES"),
    # Compte de resultat
    'TA': _lt("Sales of goods for resale"),
    'RA': _lt("Purchases of goods for resale"),
    'RB': _lt("Change in inventories of goods for resale"),
    'XA': _lt("GROSS MARGIN ON GOODS (sum TA to RB)"),
    'TB': _lt("Sales of manufactured products"),
    'TC': _lt("Work and services sold"),
    'TD': _lt("Ancillary income"),
    'XB': _lt("TURNOVER (A + B + C + D)"),
    'TE': _lt("Stored production (or destocking)"),
    'TF': _lt("Capitalised production"),
    'TG': _lt("Operating grants"),
    'TH': _lt("Other income"),
    'TI': _lt("Transfers of operating expenses"),
    'RC': _lt("Purchases of raw materials and related supplies"),
    'RD': _lt("Change in inventories of raw materials and related supplies"),
    'RE': _lt("Other purchases"),
    'RF': _lt("Change in inventories of other supplies"),
    'RG': _lt("Transport"),
    'RH': _lt("External services"),
    'RI': _lt("Taxes and duties"),
    'RJ': _lt("Other expenses"),
    'XC': _lt("VALUE ADDED (XB + RA + RB) + (sum TE to RJ)"),
    'RK': _lt("Personnel expenses"),
    'XD': _lt("GROSS OPERATING SURPLUS (XC + RK)"),
    'TJ': _lt("Reversals of depreciation, provisions and impairment"),
    'RL': _lt("Depreciation, provisions and impairment"),
    'XE': _lt("OPERATING RESULT (XD + TJ + RL)"),
    'TK': _lt("Financial and similar income"),
    'TL': _lt("Reversals of financial provisions and impairment"),
    'TM': _lt("Transfers of financial expenses"),
    'RM': _lt("Financial and similar expenses"),
    'RN': _lt("Financial provisions and impairment"),
    'XF': _lt("FINANCIAL RESULT (sum TK to RN)"),
    'XG': _lt("RESULT OF ORDINARY ACTIVITIES (XE + XF)"),
    'TN': _lt("Proceeds from disposals of fixed assets"),
    'TO': _lt("Other income outside ordinary activities (HAO)"),
    'RO': _lt("Book value of fixed assets disposed of"),
    'RP': _lt("Other expenses outside ordinary activities (HAO)"),
    'XH': _lt("RESULT OUTSIDE ORDINARY ACTIVITIES (sum TN to RP)"),
    'RQ': _lt("Employee profit-sharing"),
    'RS': _lt("Income tax"),
    'XI': _lt("NET RESULT (XG + XH + RQ + RS)"),
    'h_disposals': _lt("Disposals of fixed assets"),
    'h_other_hao': _lt("Other items outside ordinary activities"),
    'h_below': _lt("Below the result outside ordinary activities"),
    'X_gain': _lt("Gain or loss on disposals (TN + RO)"),
    # Tableau des flux de tresorerie
    'ZA': _lt("Net cash at the start of the period (cash - assets less cash - liabilities)"),
    'h_operating': _lt("Cash flows from operating activities"),
    'FA': _lt("Overall self-financing capacity (CAFG)"),
    'FB': _lt("- Change in current assets outside ordinary activities (HAO)"),
    'FC': _lt("- Change in inventories"),
    'FD': _lt("- Change in receivables"),
    'FE': _lt("+ Change in current liabilities"),
    'ZB': _lt("Cash flows from operating activities (sum FA to FE)"),
    'h_investing': _lt("Cash flows from investing activities"),
    'FF': _lt("- Payments for acquisitions of intangible assets"),
    'FG': _lt("- Payments for acquisitions of property, plant and equipment"),
    'FH': _lt("- Payments for acquisitions of financial assets"),
    'FI': _lt("+ Receipts from disposals of intangible assets and property, plant and equipment"),
    'FJ': _lt("+ Receipts from disposals of financial assets"),
    'ZC': _lt("Cash flows from investing activities (sum FF to FJ)"),
    'h_equity': _lt("Cash flows from equity financing"),
    'FK': _lt("+ Capital increases through new contributions"),
    'FL': _lt("+ Investment grants received"),
    'FM': _lt("- Withdrawals from capital"),
    'FN': _lt("- Dividends paid"),
    'ZD': _lt("Cash flows from equity financing (sum FK to FN)"),
    'h_debt': _lt("Cash flows from external financing"),
    'FO': _lt("+ Borrowings"),
    'FP': _lt("+ Other financial debts"),
    'FQ': _lt("- Repayments of borrowings and other financial debts"),
    'ZE': _lt("Cash flows from external financing (sum FO to FQ)"),
    'ZF': _lt("Cash flows from financing activities (D + E)"),
    'ZG': _lt("CHANGE IN NET CASH FOR THE PERIOD (B + C + F)"),
    'ZH': _lt("Net cash at the end of the period (G + A)"),
    # Notes
    'h_receivables': _lt("Receivables"),
    'h_payables': _lt("Payables"),
    'T_receivables': _lt("Total receivables"),
    'T_payables': _lt("Total payables"),
}


def _labelled(rows):
    """The rows with their label, by their key: (kind, key, label, level, extra)."""
    return [(row[0], row[1], LABELS[row[1]]) + tuple(row[2:]) for row in rows]


def is_ref(key):
    """Whether ``key`` is a REF of the model statements (two capital letters)."""
    return len(key) == 2 and key.isalpha() and key.isupper()


# ---------------------------------------------------------------------------------------------------------------
# Bilan
# ---------------------------------------------------------------------------------------------------------------
# (kind, key, level, extra): kind 'title' (a heading), 'line' (accounts), 'total' (extra: the lines and totals it
# adds up). A total may come before the lines it adds up, as the headings with amounts of the model (AD, AI...).

BILAN_ASSETS = _labelled([
    ('title', 'h_assets', 0, None),
    ('total', 'AD', 1, ('AE', 'AF', 'AG', 'AH')),
    ('line', 'AE', 2, None),
    ('line', 'AF', 2, None),
    ('line', 'AG', 2, None),
    ('line', 'AH', 2, None),
    ('total', 'AI', 1, ('AJ', 'AK', 'AL', 'AM', 'AN')),
    ('line', 'AJ', 2, None),
    ('line', 'AK', 2, None),
    ('line', 'AL', 2, None),
    ('line', 'AM', 2, None),
    ('line', 'AN', 2, None),
    ('line', 'AP', 1, None),
    ('total', 'AQ', 1, ('AR', 'AS')),
    ('line', 'AR', 2, None),
    ('line', 'AS', 2, None),
    ('total', 'AZ', 0, ('AD', 'AI', 'AP', 'AQ')),
    ('line', 'BA', 1, None),
    ('line', 'BB', 1, None),
    ('total', 'BG', 1, ('BH', 'BI', 'BJ')),
    ('line', 'BH', 2, None),
    ('line', 'BI', 2, None),
    ('line', 'BJ', 2, None),
    ('total', 'BK', 0, ('BA', 'BB', 'BG')),
    ('line', 'BQ', 1, None),
    ('line', 'BR', 1, None),
    ('line', 'BS', 1, None),
    ('total', 'BT', 0, ('BQ', 'BR', 'BS')),
    ('line', 'BU', 1, None),
    ('total', 'BZ', 0, ('AZ', 'BK', 'BT', 'BU')),
])

BILAN_LIABILITIES = _labelled([
    ('title', 'h_liabilities', 0, None),
    ('line', 'CA', 1, None),
    ('line', 'CB', 1, None),
    ('line', 'CD', 1, None),
    ('line', 'CE', 1, None),
    ('line', 'CF', 1, None),
    ('line', 'CG', 1, None),
    ('line', 'CH', 1, None),
    ('line', 'CJ', 1, None),
    ('line', 'CL', 1, None),
    ('line', 'CM', 1, None),
    ('total', 'CP', 0, ('CA', 'CB', 'CD', 'CE', 'CF', 'CG', 'CH', 'CJ', 'CL', 'CM')),
    ('line', 'DA', 1, None),
    ('line', 'DB', 1, None),
    ('line', 'DC', 1, None),
    ('total', 'DD', 0, ('DA', 'DB', 'DC')),
    ('total', 'DF', 0, ('CP', 'DD')),
    ('line', 'DH', 1, None),
    ('line', 'DI', 1, None),
    ('line', 'DJ', 1, None),
    ('line', 'DK', 1, None),
    ('line', 'DM', 1, None),
    ('line', 'DN', 1, None),
    ('total', 'DP', 0, ('DH', 'DI', 'DJ', 'DK', 'DM', 'DN')),
    ('line', 'DQ', 1, None),
    ('line', 'DR', 1, None),
    ('total', 'DT', 0, ('DQ', 'DR')),
    ('line', 'DV', 1, None),
    ('total', 'DZ', 0, ('DF', 'DP', 'DT', 'DV')),
])

ASSET_LINES = {row[1] for row in BILAN_ASSETS if row[0] == 'line'}
LIABILITY_LINES = {row[1] for row in BILAN_LIABILITIES if row[0] == 'line'}
FIXED_ASSET_LINES = ('AE', 'AF', 'AG', 'AH', 'AJ', 'AK', 'AL', 'AM', 'AN', 'AP', 'AR', 'AS')
TREASURY_LINES = ('BQ', 'BR', 'BS', 'DQ', 'DR')

# the notes of the model statements next to their lines
NOTES = {
    'AD': '3', 'AI': '3', 'AP': '3', 'AQ': '4', 'BA': '5', 'BB': '6', 'BH': '17', 'BI': '7', 'BJ': '8', 'BQ': '9',
    'BR': '10', 'BS': '11', 'BU': '12', 'CA': '13', 'CB': '13', 'CD': '14', 'CE': '3e', 'CF': '14', 'CG': '14',
    'CH': '14', 'CL': '15', 'CM': '15', 'DA': '16', 'DB': '16', 'DC': '16', 'DH': '5', 'DI': '7', 'DJ': '17',
    'DK': '18', 'DM': '19', 'DN': '19', 'DQ': '20', 'DR': '20', 'DV': '12',
    'TA': '21', 'RA': '22', 'RB': '6', 'TB': '21', 'TC': '21', 'TD': '21', 'TE': '6', 'TF': '21', 'TG': '21',
    'TH': '21', 'TI': '12', 'RC': '22', 'RD': '6', 'RE': '22', 'RF': '6', 'RG': '23', 'RH': '24', 'RI': '25',
    'RJ': '26', 'RK': '27', 'TJ': '28', 'RL': '3C&28', 'TK': '29', 'TL': '28', 'TM': '12', 'RM': '29',
    'RN': '3C&28', 'TN': '3D', 'TO': '30', 'RO': '3D', 'RP': '30', 'RQ': '30',
}

# where the balance of an account goes, by the longest prefix of its code: a line for any balance, or (line of a
# debit balance, line of a credit balance) for the accounts that change side with their balance. ':A' puts the
# amount in the depreciation column of an asset line (accounts 28, 29, 39, 49, 59).
BILAN_RULES = {
    # class 1: equity, financial debts, provisions
    '1': 'DA',
    '10': 'CA', '101': 'CA', '102': 'CA', '103': 'CA', '104': 'CA', '105': 'CD', '106': 'CE', '109': 'CB',
    '11': 'CF', '111': 'CF', '112': 'CF', '113': 'CF', '118': 'CG',
    '12': 'CH', '13': 'CJ', '14': 'CL', '15': 'CM',
    '16': 'DA', '17': 'DB', '18': 'DA', '19': 'DC',
    # class 2: fixed assets, their depreciation (28) and impairment (29)
    '2': 'AM',
    '21': 'AH', '211': 'AE', '2181': 'AE', '2191': 'AE', '212': 'AF', '213': 'AF', '214': 'AF', '2193': 'AF',
    '215': 'AG', '216': 'AG',
    '22': 'AJ',
    '23': 'AK', '234': 'AL', '235': 'AL', '238': 'AL', '2392': 'AL', '2393': 'AL', '2394': 'AL',
    '24': 'AM', '245': 'AN', '2495': 'AN',
    '25': 'AP', '26': 'AR', '27': 'AS',
    '28': 'AM:A', '281': 'AH:A', '2811': 'AE:A', '2818': 'AH:A', '28181': 'AE:A', '2812': 'AF:A', '2813': 'AF:A',
    '2814': 'AF:A', '2815': 'AG:A', '2816': 'AG:A', '282': 'AJ:A', '283': 'AK:A', '2834': 'AL:A',
    '2835': 'AL:A', '2838': 'AL:A', '284': 'AM:A', '2845': 'AN:A',
    '29': 'AS:A', '291': 'AH:A', '2911': 'AE:A', '2912': 'AF:A', '2913': 'AF:A', '2914': 'AF:A',
    '2915': 'AG:A', '2916': 'AG:A', '292': 'AJ:A', '293': 'AK:A', '2934': 'AL:A', '2935': 'AL:A',
    '2938': 'AL:A', '294': 'AM:A', '2945': 'AN:A', '295': 'AP:A', '296': 'AR:A', '297': 'AS:A',
    # class 3: inventories and their impairment
    '3': 'BB', '31': 'BB', '32': 'BB', '33': 'BB', '34': 'BB', '35': 'BB', '36': 'BB', '37': 'BB', '38': 'BB',
    '39': 'BB:A',
    # class 4: third parties, on the side of their balance
    '4': ('BJ', 'DM'),
    '40': ('BH', 'DJ'), '409': ('BH', 'DJ'),
    '41': ('BI', 'DI'), '419': ('BI', 'DI'),
    '42': ('BJ', 'DK'), '43': ('BJ', 'DK'), '44': ('BJ', 'DK'),
    '45': ('BJ', 'DM'), '46': ('BJ', 'DM'), '47': ('BJ', 'DM'),
    '476': 'BJ', '477': 'DM', '478': 'BU', '479': 'DV',
    '48': ('BA', 'DH'),
    '49': 'BJ:A', '490': 'BH:A', '491': 'BI:A', '498': 'BA:A', '499': 'DN',
    # class 5: cash and short-term bank credits
    '5': ('BS', 'DR'),
    '50': 'BQ', '51': 'BR', '52': ('BS', 'DR'), '53': ('BS', 'DR'), '54': ('BS', 'DR'), '55': ('BS', 'DR'),
    '56': ('BS', 'DR'), '57': ('BS', 'DR'), '58': ('BS', 'DR'), '564': ('BS', 'DQ'), '565': ('BS', 'DQ'),
    '59': 'BS:A', '590': 'BQ:A', '591': 'BR:A', '599': 'DN',
}

# an account out of the chart (no prefix above) sits on the side of its balance
BILAN_UNKNOWN = ('BJ', 'DM')

# ---------------------------------------------------------------------------------------------------------------
# Compte de resultat
# ---------------------------------------------------------------------------------------------------------------
# kind 'line' (income and expenses: credit printed positive, debit negative, as in the model), 'total' (extra:
# the lines and totals it adds up), 'title'.

INCOME_STATEMENT = _labelled([
    ('line', 'TA', 1, None),
    ('line', 'RA', 1, None),
    ('line', 'RB', 1, None),
    ('total', 'XA', 0, ('TA', 'RA', 'RB')),
    ('line', 'TB', 1, None),
    ('line', 'TC', 1, None),
    ('line', 'TD', 1, None),
    ('total', 'XB', 0, ('TA', 'TB', 'TC', 'TD')),
    ('line', 'TE', 1, None),
    ('line', 'TF', 1, None),
    ('line', 'TG', 1, None),
    ('line', 'TH', 1, None),
    ('line', 'TI', 1, None),
    ('line', 'RC', 1, None),
    ('line', 'RD', 1, None),
    ('line', 'RE', 1, None),
    ('line', 'RF', 1, None),
    ('line', 'RG', 1, None),
    ('line', 'RH', 1, None),
    ('line', 'RI', 1, None),
    ('line', 'RJ', 1, None),
    ('total', 'XC', 0, ('XB', 'RA', 'RB', 'TE', 'TF', 'TG', 'TH', 'TI', 'RC', 'RD', 'RE', 'RF', 'RG', 'RH',
                        'RI', 'RJ')),
    ('line', 'RK', 1, None),
    ('total', 'XD', 0, ('XC', 'RK')),
    ('line', 'TJ', 1, None),
    ('line', 'RL', 1, None),
    ('total', 'XE', 0, ('XD', 'TJ', 'RL')),
    ('line', 'TK', 1, None),
    ('line', 'TL', 1, None),
    ('line', 'TM', 1, None),
    ('line', 'RM', 1, None),
    ('line', 'RN', 1, None),
    ('total', 'XF', 0, ('TK', 'TL', 'TM', 'RM', 'RN')),
    ('total', 'XG', 0, ('XE', 'XF')),
    ('line', 'TN', 1, None),
    ('line', 'TO', 1, None),
    ('line', 'RO', 1, None),
    ('line', 'RP', 1, None),
    ('total', 'XH', 0, ('TN', 'TO', 'RO', 'RP')),
    ('line', 'RQ', 1, None),
    ('line', 'RS', 1, None),
    ('total', 'XI', 0, ('XG', 'XH', 'RQ', 'RS')),
])

INCOME_LINES = {row[1] for row in INCOME_STATEMENT if row[0] == 'line'}

# the activities outside ordinary activities (class 8), account by account (note on the HAO items)
HAO_NOTE = _labelled([
    ('title', 'h_disposals', 0, None),
    ('line', 'TN', 1, None),
    ('line', 'RO', 1, None),
    ('total', 'X_gain', 1, ('TN', 'RO')),
    ('title', 'h_other_hao', 0, None),
    ('line', 'TO', 1, None),
    ('line', 'RP', 1, None),
    ('total', 'XH', 0, ('TN', 'TO', 'RO', 'RP')),
    ('title', 'h_below', 0, None),
    ('line', 'RQ', 1, None),
    ('line', 'RS', 1, None),
])

INCOME_RULES = {
    # class 6: expenses
    '6': 'RJ',
    '60': 'RE', '601': 'RA', '602': 'RC', '603': 'RF', '6031': 'RB', '6032': 'RD', '6033': 'RF',
    '61': 'RG', '62': 'RH', '63': 'RH', '64': 'RI', '65': 'RJ', '66': 'RK', '67': 'RM',
    '68': 'RL', '69': 'RL', '697': 'RN',
    # class 7: income
    '7': 'TH',
    '70': 'TB', '701': 'TA', '702': 'TB', '703': 'TB', '704': 'TB', '705': 'TC', '706': 'TC', '707': 'TD',
    '7091': 'TA', '7092': 'TB', '7093': 'TB', '7094': 'TB', '7095': 'TC', '7096': 'TC', '7097': 'TD',
    '71': 'TG', '72': 'TF', '73': 'TE', '75': 'TH', '77': 'TK', '78': 'TI', '781': 'TI', '787': 'TM',
    '79': 'TJ', '797': 'TL',
    # class 8: outside ordinary activities, profit-sharing, income tax
    '8': 'RP',
    '81': 'RO', '82': 'TN', '83': 'RP', '84': 'TO', '85': 'RP', '86': 'TO', '87': 'RQ', '88': 'TO', '89': 'RS',
}

# ---------------------------------------------------------------------------------------------------------------
# Tableau des flux de tresorerie
# ---------------------------------------------------------------------------------------------------------------

CASH_FLOW = _labelled([
    ('line', 'ZA', 0, None),
    ('title', 'h_operating', 0, None),
    ('line', 'FA', 1, None),
    ('line', 'FB', 1, None),
    ('line', 'FC', 1, None),
    ('line', 'FD', 1, None),
    ('line', 'FE', 1, None),
    ('total', 'ZB', 0, ('FA', 'FB', 'FC', 'FD', 'FE')),
    ('title', 'h_investing', 0, None),
    ('line', 'FF', 1, None),
    ('line', 'FG', 1, None),
    ('line', 'FH', 1, None),
    ('line', 'FI', 1, None),
    ('line', 'FJ', 1, None),
    ('total', 'ZC', 0, ('FF', 'FG', 'FH', 'FI', 'FJ')),
    ('title', 'h_equity', 0, None),
    ('line', 'FK', 1, None),
    ('line', 'FL', 1, None),
    ('line', 'FM', 1, None),
    ('line', 'FN', 1, None),
    ('total', 'ZD', 0, ('FK', 'FL', 'FM', 'FN')),
    ('title', 'h_debt', 0, None),
    ('line', 'FO', 1, None),
    ('line', 'FP', 1, None),
    ('line', 'FQ', 1, None),
    ('total', 'ZE', 0, ('FO', 'FP', 'FQ')),
    ('total', 'ZF', 0, ('ZD', 'ZE')),
    ('total', 'ZG', 0, ('ZB', 'ZC', 'ZF')),
    ('total', 'ZH', 0, ('ZA', 'ZG')),
])

CASH_FLOW_NOTES = {'ZA': 'A', 'ZB': 'B', 'ZC': 'C', 'ZD': 'D', 'ZE': 'E', 'ZF': 'F', 'ZG': 'G', 'ZH': 'H'}

# the line of the cash flow statement the change of a balance sheet line goes to; None: the net cash itself.
# The capital (FK/FM) and the financial debts (FO/FP/FQ) are split by the side of their movements.
CASH_FLOW_OF_LINE = {
    'AE': 'FF', 'AF': 'FF', 'AG': 'FF', 'AH': 'FF',
    'AJ': 'FG', 'AK': 'FG', 'AL': 'FG', 'AM': 'FG', 'AN': 'FG', 'AP': 'FG',
    'AR': 'FH', 'AS': 'FH',
    'BA': 'FB', 'BB': 'FC', 'BH': 'FD', 'BI': 'FD', 'BJ': 'FD', 'BU': 'FD',
    'DH': 'FE', 'DI': 'FE', 'DJ': 'FE', 'DK': 'FE', 'DM': 'FE', 'DN': 'FE', 'DV': 'FE',
    'CA': 'FK', 'CB': 'FK', 'CD': 'FK', 'CE': 'FG', 'CF': 'FN', 'CG': 'FN', 'CH': 'FN', 'CJ': 'FN', 'CL': 'FL',
    'CM': 'FA', 'DA': 'FO', 'DB': 'FP', 'DC': 'FA',
    'BQ': None, 'BR': None, 'BS': None, 'DQ': None, 'DR': None,
}

# accounts whose flows go to another line than the one of their balance sheet line, by the prefix of their code
CASH_FLOW_RULES = {
    '481': 'FG', '482': 'FG', '485': 'FI', '461': 'FK', '467': 'FK', '465': 'FN',
}

# the borrowings among the financial debts (FO); the other financial debts go to FP
BORROWING_PREFIXES = ('161', '162')


def longest_prefix(code, rules):
    """The rule of the longest prefix of ``code`` in ``rules``, or None."""
    for size in range(len(code or ''), 0, -1):
        rule = rules.get(code[:size])
        if rule is not None:
            return rule
    return None


def code_rule(code, earnings):
    """(rule, known) of the account ``code`` from the SYSCOHADA tables: a Compte de resultat line for an income
    or expense account, a Bilan rule for the others. Known is False when only the class of the code (its first
    digit) places it, or nothing."""
    rules = INCOME_RULES if earnings else BILAN_RULES
    for size in range(len(code or ''), 0, -1):
        rule = rules.get(code[:size])
        if rule is not None:
            return rule, size > 1
    return None, False


def bilan_side(rule, balance):
    """(line, column) of a Bilan ``rule`` for a balance (debit - credit): column 'gross' or 'depreciation' for an
    asset line, 'amount' for a liability line."""
    if isinstance(rule, tuple):
        rule = rule[0] if balance >= 0 else rule[1]
    line, _sep, column = rule.partition(':')
    if line in LIABILITY_LINES:
        return line, 'amount'
    return line, 'depreciation' if column == 'A' else 'gross'


def mapping_selection():
    """The lines an account can be mapped to: (value, label) of the Bilan lines (gross and depreciation for an
    asset line) and of the Compte de resultat lines."""
    values = []
    for kind, key, label, _level, _extra in BILAN_ASSETS:
        if kind == 'line':
            values.append((key, '%s - %s' % (key, label)))
            values.append(('%s:A' % key, '%s - %s (-)' % (key, label)))
    for kind, key, label, _level, _extra in BILAN_LIABILITIES + INCOME_STATEMENT:
        if kind == 'line':
            values.append((key, '%s - %s' % (key, label)))
    return values
