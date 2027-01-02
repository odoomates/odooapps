"""The statements of the Hungarian Accounting Act (Act C of 2000) as data: the lines of the balance sheet (annex 1,
version A) and of the income statement by the total cost method (annex 2), and the line of every account of the
Hungarian chart of accounts by the prefix of its code.

Nothing here reads the database: the reports give the balances, these tables say where they go."""
from odoo.tools import LazyTranslate

_lt = LazyTranslate(__name__)

# an account takes the line of the longest prefix of its code
BALANCE_PREFIXES = {
    '11': 'A.I.4', '111': 'A.I.1', '112': 'A.I.2', '113': 'A.I.3', '114': 'A.I.4', '115': 'A.I.5', '117': 'A.I.7',
    '12': 'A.II.1', '127': 'A.II.7', '13': 'A.II.2', '137': 'A.II.7', '14': 'A.II.3', '147': 'A.II.7',
    '15': 'A.II.4', '157': 'A.II.7', '16': 'A.II.5',
    '17': 'A.III.5', '171': 'A.III.1', '172': 'A.III.3', '173': 'A.III.5', '177': 'A.III.9', '178': 'A.III.10',
    '18': 'A.III.8', '188': 'A.III.10',
    '19': 'A.III.7', '191': 'A.III.2', '192': 'A.III.6', '194': 'A.III.2', '195': 'A.III.6',
    '2': 'B.I.1', '23': 'B.I.2', '24': 'B.I.3', '25': 'B.I.4', '26': 'B.I.5', '27': 'B.I.5', '28': 'B.I.5',
    '31': 'B.II.1', '318': 'B.II.7', '32': 'B.II.2', '322': 'B.II.3', '326': 'B.II.3', '33': 'B.II.4',
    '323': 'D.II', '324': 'D.II', '332': 'D.II', '333': 'D.II', '34': 'B.II.5',
    '35': 'B.II.6', '351': 'A.I.6', '352': 'A.II.6', '353': 'B.I.6', '36': 'B.II.6',
    '37': 'B.III.5', '371': 'B.III.1', '372': 'B.III.2', '373': 'B.III.3', '374': 'B.III.4', '378': 'B.III.6',
    '38': 'B.IV.2', '381': 'B.IV.1', '382': 'B.IV.1', '383': 'B.IV.1',
    '39': 'C.2', '391': 'C.1', '393': 'C.3',
    '41': 'D.IV', '411': 'D.I', '412': 'D.III', '414': 'D.V', '417': 'D.VI.1', '4172': 'D.VI.2',
    '42': 'E.3', '421': 'E.1', '422': 'E.2',
    '43': 'F.I.4', '431': 'F.I.1', '432': 'F.I.2', '433': 'F.I.3',
    '44': 'F.II.9', '441': 'F.II.1', '442': 'F.II.2', '443': 'F.II.3', '444': 'F.II.4', '445': 'F.II.5',
    '446': 'F.II.6', '447': 'F.II.7', '448': 'F.II.8',
    '45': 'F.III.4', '451': 'F.III.1', '452': 'F.III.2', '453': 'F.III.3', '456': 'F.III.5', '457': 'F.III.6',
    '458': 'F.III.7', '459': 'F.III.8', '46': 'F.III.9', '47': 'F.III.9', '4796': 'F.III.10',
    '48': 'G.2', '481': 'G.1', '483': 'G.3',
}
INCOME_PREFIXES = {
    '5': '06', '51': '05', '53': '07', '54': '10', '55': '11', '56': '12', '57': 'VI', '581': '03', '582': '04',
    '8': 'VII', '811': '05', '812': '06', '813': '07', '814': '08', '815': '09', '821': '10', '822': '11',
    '823': '12', '83': 'VI', '871': '18', '872': '19', '873': '20', '874': '21', '87': '22', '89': 'X',
    '9': 'III', '91': '01', '92': '01', '93': '02', '94': '02', '971': '13', '972': '14', '973': '15', '974': '16',
    '97': '17',
}
# the depreciation and impairment accounts the chart keeps for several lines: the line of the largest balance among the
# accounts of the group, with a notice
SHARED_PREFIXES = {
    '118': ('111', '112', '113', '114', '115'), '119': ('111', '112', '113', '114', '115'),
    '179': ('171', '172', '173'), '199': ('191', '192', '193', '194', '195', '196', '197'),
    '359': ('351', '352', '353', '354', '355'),
}
# the VAT accounts are one claim or one debt
NETTED_PREFIXES = ('466', '467', '468')
# the functional accounts of the turnover cost method, not used with the total cost method
FUNCTIONAL_PREFIXES = ('85',)
# the impairment accounts of the receivables are in credit and reduce their item
IMPAIRMENT_PREFIXES = ('315', '319', '325', '326', '339', '345', '349', '359', '369')
# a balance on the wrong side shows on the other side of the balance sheet
SWITCH_ASSET = {
    'B.II.1': 'F.III.9', 'B.II.2': 'F.III.6', 'B.II.3': 'F.III.7', 'B.II.4': 'F.III.8', 'B.II.6': 'F.III.9',
    'B.IV.1': 'F.III.2', 'B.IV.2': 'F.III.2'}
SWITCH_LIABILITY = {
    'F.III.3': 'B.II.6', 'F.III.4': 'B.II.6', 'F.III.6': 'B.II.2', 'F.III.7': 'B.II.3', 'F.III.8': 'B.II.4',
    'F.III.9': 'B.II.6'}
# accounts whose code is not on the chart, by type
BALANCE_TYPES = {
    'asset_receivable': 'B.II.1', 'asset_cash': 'B.IV.2', 'asset_current': 'B.II.6', 'asset_non_current': 'A.III.7',
    'asset_prepayments': 'C.2', 'asset_fixed': 'A.II.3', 'liability_payable': 'F.III.4',
    'liability_credit_card': 'F.III.2', 'liability_current': 'F.III.9', 'liability_non_current': 'F.II.9',
    'equity': 'D.IV', 'equity_unaffected': 'D.IV'}
INCOME_TYPES = {
    'income': '01', 'income_other': 'III', 'expense': 'VII', 'expense_other': 'VII', 'expense_depreciation': 'VI',
    'expense_direct_cost': '05'}

# the "of which" lines: (line, prefixes), shown under the line, in no total
OF_WHICH = {
    'F.III.1': ('4511',), 'III': ('966',), 'VII': ('866',), '13': ('9711',), '14': ('9721',), '15': ('9731',),
    '16': ('9741',), '17': ('9791',), '18': ('8711',), '19': ('8721',), '20': ('8731',), '22': ('8791',),
}

LABELS = {
    'assets': _lt("Assets"),
    'A': _lt("A. Fixed assets"),
    'A.I': _lt("I. Intangible assets"),
    'A.I.1': _lt("1. Capitalized cost of foundation and restructuring"),
    'A.I.2': _lt("2. Capitalized cost of research and development"),
    'A.I.3': _lt("3. Rights representing assets"),
    'A.I.4': _lt("4. Intellectual property"),
    'A.I.5': _lt("5. Goodwill"),
    'A.I.6': _lt("6. Advances on intangible assets"),
    'A.I.7': _lt("7. Value adjustments of intangible assets"),
    'A.II': _lt("II. Tangible assets"),
    'A.II.1': _lt("1. Land and buildings and related rights"),
    'A.II.2': _lt("2. Technical equipment, machinery and vehicles"),
    'A.II.3': _lt("3. Other equipment, fittings and vehicles"),
    'A.II.4': _lt("4. Breeding stock"),
    'A.II.5': _lt("5. Assets under construction, renovations"),
    'A.II.6': _lt("6. Advances on assets under construction"),
    'A.II.7': _lt("7. Value adjustments of tangible assets"),
    'A.III': _lt("III. Financial investments"),
    'A.III.1': _lt("1. Long-term participations in affiliated companies"),
    'A.III.2': _lt("2. Long-term loans to affiliated companies"),
    'A.III.3': _lt("3. Long-term significant participations"),
    'A.III.4': _lt("4. Long-term loans to companies with a significant participation"),
    'A.III.5': _lt("5. Other long-term participations"),
    'A.III.6': _lt("6. Long-term loans to companies with another participation"),
    'A.III.7': _lt("7. Other long-term loans"),
    'A.III.8': _lt("8. Long-term debt securities"),
    'A.III.9': _lt("9. Value adjustments of financial investments"),
    'A.III.10': _lt("10. Valuation difference of financial investments"),
    'A.IV': _lt("IV. Deferred tax assets"),
    'B': _lt("B. Current assets"),
    'B.I': _lt("I. Inventories"),
    'B.I.1': _lt("1. Materials"),
    'B.I.2': _lt("2. Work in progress and semi-finished products"),
    'B.I.3': _lt("3. Young, fattened and other animals"),
    'B.I.4': _lt("4. Finished products"),
    'B.I.5': _lt("5. Goods for resale"),
    'B.I.6': _lt("6. Advances on inventories"),
    'B.II': _lt("II. Receivables"),
    'B.II.1': _lt("1. Trade receivables (customers)"),
    'B.II.2': _lt("2. Receivables from affiliated companies"),
    'B.II.3': _lt("3. Receivables from companies with a significant participation"),
    'B.II.4': _lt("4. Receivables from companies with another participation"),
    'B.II.5': _lt("5. Bills receivable"),
    'B.II.6': _lt("6. Other receivables"),
    'B.II.7': _lt("7. Valuation difference of receivables"),
    'B.II.8': _lt("8. Positive valuation difference of derivatives"),
    'B.III': _lt("III. Securities"),
    'B.III.1': _lt("1. Participations in affiliated companies"),
    'B.III.2': _lt("2. Significant participations"),
    'B.III.3': _lt("3. Other participations"),
    'B.III.4': _lt("4. Own shares"),
    'B.III.5': _lt("5. Debt securities held for trading"),
    'B.III.6': _lt("6. Valuation difference of securities"),
    'B.IV': _lt("IV. Cash and bank"),
    'B.IV.1': _lt("1. Cash and cheques"),
    'B.IV.2': _lt("2. Bank deposits"),
    'C': _lt("C. Prepayments and accrued income"),
    'C.1': _lt("1. Accrued income"),
    'C.2': _lt("2. Prepaid costs and expenses"),
    'C.3': _lt("3. Deferred expenses"),
    'total_assets': _lt("TOTAL ASSETS"),
    'sources': _lt("Equity and liabilities"),
    'D': _lt("D. Equity"),
    'D.I': _lt("I. Subscribed capital"),
    'D.II': _lt("II. Subscribed capital unpaid (-)"),
    'D.III': _lt("III. Capital reserve"),
    'D.IV': _lt("IV. Retained earnings"),
    'D.V': _lt("V. Tied-up reserve"),
    'D.VI': _lt("VI. Valuation reserve"),
    'D.VI.1': _lt("1. Valuation reserve of value adjustments"),
    'D.VI.2': _lt("2. Valuation reserve of fair valuation"),
    'D.VII': _lt("VII. Profit or loss after tax"),
    'E': _lt("E. Provisions"),
    'E.1': _lt("1. Provisions for expected liabilities"),
    'E.2': _lt("2. Provisions for future costs"),
    'E.3': _lt("3. Other provisions"),
    'F': _lt("F. Liabilities"),
    'F.I': _lt("I. Subordinated liabilities"),
    'F.I.1': _lt("1. Subordinated liabilities to affiliated companies"),
    'F.I.2': _lt("2. Subordinated liabilities to companies with a significant participation"),
    'F.I.3': _lt("3. Subordinated liabilities to companies with another participation"),
    'F.I.4': _lt("4. Subordinated liabilities to other entities"),
    'F.II': _lt("II. Long-term liabilities"),
    'F.II.1': _lt("1. Long-term loans received"),
    'F.II.2': _lt("2. Convertible bonds"),
    'F.II.3': _lt("3. Debts from the issue of bonds"),
    'F.II.4': _lt("4. Investment and development credits"),
    'F.II.5': _lt("5. Other long-term credits"),
    'F.II.6': _lt("6. Long-term liabilities to affiliated companies"),
    'F.II.7': _lt("7. Long-term liabilities to companies with a significant participation"),
    'F.II.8': _lt("8. Long-term liabilities to companies with another participation"),
    'F.II.9': _lt("9. Other long-term liabilities"),
    'F.II.10': _lt("10. Deferred tax liabilities"),
    'F.III': _lt("III. Short-term liabilities"),
    'F.III.1': _lt("1. Short-term loans"),
    'F.III.1x': _lt("of which: convertible bonds"),
    'F.III.2': _lt("2. Short-term credits"),
    'F.III.3': _lt("3. Advances received from customers"),
    'F.III.4': _lt("4. Trade payables (suppliers)"),
    'F.III.5': _lt("5. Bills payable"),
    'F.III.6': _lt("6. Short-term liabilities to affiliated companies"),
    'F.III.7': _lt("7. Short-term liabilities to companies with a significant participation"),
    'F.III.8': _lt("8. Short-term liabilities to companies with another participation"),
    'F.III.9': _lt("9. Other short-term liabilities"),
    'F.III.10': _lt("10. Valuation difference of liabilities"),
    'F.III.11': _lt("11. Negative valuation difference of derivatives"),
    'G': _lt("G. Accruals and deferred income"),
    'G.1': _lt("1. Deferred revenue"),
    'G.2': _lt("2. Accrued costs and expenses"),
    'G.3': _lt("3. Deferred income"),
    'total_sources': _lt("TOTAL EQUITY AND LIABILITIES"),
    '01': _lt("01. Net domestic sales"),
    '02': _lt("02. Net export sales"),
    'I': _lt("I. Net sales"),
    '03': _lt("03. Change in inventories of own production"),
    '04': _lt("04. Own work capitalized"),
    'II': _lt("II. Capitalized value of own performance"),
    'III': _lt("III. Other income"),
    'IIIx': _lt("of which: reversal of impairment"),
    '05': _lt("05. Cost of materials"),
    '06': _lt("06. Services used"),
    '07': _lt("07. Other services"),
    '08': _lt("08. Cost of goods sold"),
    '09': _lt("09. Services sold (intermediated)"),
    'IV': _lt("IV. Material expenses"),
    '10': _lt("10. Wages"),
    '11': _lt("11. Other payments to personnel"),
    '12': _lt("12. Contributions on wages"),
    'V': _lt("V. Personnel expenses"),
    'VI': _lt("VI. Depreciation"),
    'VII': _lt("VII. Other expenses"),
    'VIIx': _lt("of which: impairment"),
    'PA': _lt("A. Operating profit or loss"),
    '13': _lt("13. Dividends and shares received (due)"),
    '13x': _lt("of which: from affiliated companies"),
    '14': _lt("14. Income and exchange gains from participations"),
    '14x': _lt("of which: from affiliated companies"),
    '15': _lt("15. Income and exchange gains from financial investments (securities, loans)"),
    '15x': _lt("of which: from affiliated companies"),
    '16': _lt("16. Other interest received (due) and similar income"),
    '16x': _lt("of which: from affiliated companies"),
    '17': _lt("17. Other income from financial transactions"),
    '17x': _lt("of which: valuation difference"),
    'VIII': _lt("VIII. Income from financial transactions"),
    '18': _lt("18. Expenses and exchange losses from participations"),
    '18x': _lt("of which: to affiliated companies"),
    '19': _lt("19. Expenses and exchange losses from financial investments (securities, loans)"),
    '19x': _lt("of which: to affiliated companies"),
    '20': _lt("20. Interest paid (payable) and similar expenses"),
    '20x': _lt("of which: to affiliated companies"),
    '21': _lt("21. Impairment of participations, securities, long-term loans and bank deposits"),
    '22': _lt("22. Other expenses of financial transactions"),
    '22x': _lt("of which: valuation difference"),
    'IX': _lt("IX. Expenses of financial transactions"),
    'PB': _lt("B. Profit or loss from financial transactions"),
    'PC': _lt("C. Profit or loss before tax"),
    'X': _lt("X. Tax liability"),
    'X/1': _lt("X/1. Deferred tax difference (+/-)"),
    'PD': _lt("D. Profit or loss after tax"),
}

ASSET_LETTERS = ('A', 'B', 'C')
SOURCE_LETTERS = ('D', 'E', 'F', 'G')
# the groups of the income statement: (key, lines, sign of its lines in the group)
INCOME_GROUPS = [
    ('I', ('01', '02')), ('II', ('03', '04')), ('III', ()), ('IV', ('05', '06', '07', '08', '09')),
    ('V', ('10', '11', '12')), ('VI', ()), ('VII', ()), ('PA', None),
    ('VIII', ('13', '14', '15', '16', '17')), ('IX', ('18', '19', '20', '21', '22')), ('PB', None), ('PC', None),
    ('X', ()), ('X/1', ()), ('PD', None),
]
RESULTS = {
    'PA': {'I': 1, 'II': 1, 'III': 1, 'IV': -1, 'V': -1, 'VI': -1, 'VII': -1},
    'PB': {'VIII': 1, 'IX': -1},
    'PC': {'PA': 1, 'PB': 1},
    'PD': {'PC': 1, 'X': -1, 'X/1': 1},
}
# the lines of expenses show their debit as a positive amount
EXPENSE_LINES = ('05', '06', '07', '08', '09', '10', '11', '12', 'VI', 'VII', '18', '19', '20', '21', '22', 'X')


def line_of(code, prefixes):
    """The line of the longest prefix of an account code, or None."""
    for length in range(len(code or ''), 0, -1):
        if code[:length] in prefixes:
            return prefixes[code[:length]]
    return None


def is_source(line):
    return line[0] in SOURCE_LETTERS


def _children(parent):
    depth = parent.count('.') + 1
    return [key for key in LABELS if key.startswith(parent + '.') and key.count('.') == depth
            and not key.endswith('x')]


def balance_rows(simplified):
    """[(kind, key, level, lines)] of the balance sheet, version A: 'title', 'group' (a letter or a Roman item with
    details), 'line' (an item with accounts), 'memo' (an "of which" line) and 'total'. The simplified annual report
    shows the letters and the Roman items only (section 96 (2))."""
    rows = []

    def items(key):
        children = _children(key)
        return [line for child in children for line in items(child)] if children else [key]

    def add(key, level):
        children = _children(key)
        # under a letter without Roman items the details have Arabic numerals
        arabic = key.count('.') == 2 or (key.count('.') == 1 and key.split('.')[1].isdigit())
        if simplified and arabic:
            return
        if not children or (simplified and all(child.rsplit('.', 1)[1].isdigit() for child in children)):
            rows.append(('line', key, level, items(key)))
            if key in OF_WHICH and not simplified:
                rows.append(('memo', key + 'x', level + 1, [key]))
            return
        rows.append(('group', key, level, items(key)))
        for child in children:
            add(child, level + 1)

    for title, letters, total in (('assets', ASSET_LETTERS, 'total_assets'),
                                  ('sources', SOURCE_LETTERS, 'total_sources')):
        rows.append(('title', title, 0, []))
        for letter in letters:
            add(letter, 1)
        rows.append(('total', total, 0, [line for letter in letters for line in items(letter)]))
    return rows


def income_rows(simplified):
    """[(kind, key, level, lines)] of the income statement by the total cost method."""
    rows = []
    for key, lines in INCOME_GROUPS:
        if lines is None:
            rows.append(('total', key, 0, []))
        elif not lines or simplified:
            rows.append(('line', key, 1, lines or (key,)))
            if key in OF_WHICH:
                rows.append(('memo', key + 'x', 2, [key]))
        else:
            for line in lines:
                rows.append(('line', line, 2, (line,)))
                if line in OF_WHICH:
                    rows.append(('memo', line + 'x', 3, [line]))
            rows.append(('group', key, 1, lines))
    return rows
