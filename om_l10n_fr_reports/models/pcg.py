"""The French statements of the Plan Comptable General (ANC regulation 2014-03, basic system) as data: the
lines of the Bilan and of the Compte de resultat, which accounts each line takes by the prefix of their code,
and the lines of the 3310-CA3 VAT return with the grids of the French tax report they show.

Nothing here reads the database: the reports give the balances, these tables say where they go.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the charts of accounts of l10n_fr_account, all built on the Plan Comptable General
FRENCH_CHARTS = ('fr', 'fr_comp', 'fr_asso', 'mc', 'gf', 'gp', 'mq', 're', 'yt')

# the receivable and payable accounts are read partner by partner: a customer in credit is a debt, a supplier in
# debit a receivable, as their own accounts in the subsidiary ledger would show them
PARTNER_PREFIXES = ('40', '41')

# the labels of the lines of the statements and of the CA3, by key
LABELS = {
    'a_title': _lt("ASSETS"),
    'capital_uncalled': _lt("Subscribed capital uncalled (0)"),
    'a_fixed': _lt("Fixed assets"),
    'a_intangible': _lt("Intangible assets"),
    'start_up': _lt("Start-up costs"),
    'development': _lt("Development costs"),
    'concessions': _lt("Concessions, patents, licences, trademarks, processes, software and similar rights"),
    'goodwill': _lt("Goodwill"),
    'other_intangible': _lt("Other intangible assets"),
    'intangible_progress': _lt("Intangible assets in progress"),
    'intangible_advances': _lt("Advances and down payments on intangible assets"),
    'a_tangible': _lt("Tangible assets"),
    'land': _lt("Land"),
    'buildings': _lt("Buildings"),
    'plant': _lt("Technical installations, industrial equipment and tools"),
    'other_tangible': _lt("Other tangible assets"),
    'tangible_progress': _lt("Tangible assets in progress"),
    'tangible_advances': _lt("Advances and down payments on tangible assets"),
    'a_financial': _lt("Financial assets"),
    'participations': _lt("Participating interests"),
    'participation_receivables': _lt("Receivables from participating interests"),
    'other_securities': _lt("Other long-term investments"),
    'loans': _lt("Loans"),
    'other_financial': _lt("Other financial assets"),
    'total_a1': _lt("TOTAL (I)"),
    'a_current': _lt("Current assets"),
    'a_stocks': _lt("Inventories and work in progress"),
    'raw_materials': _lt("Raw materials and other supplies"),
    'wip_goods': _lt("Goods in progress"),
    'wip_services': _lt("Services in progress"),
    'finished_goods': _lt("Intermediate and finished products"),
    'merchandise': _lt("Goods for resale"),
    'advances_paid': _lt("Advances and down payments on orders"),
    'a_receivables': _lt("Receivables"),
    'trade_receivables': _lt("Trade receivables and related accounts"),
    'other_receivables': _lt("Other receivables"),
    'capital_called': _lt("Subscribed capital called, not paid"),
    'securities': _lt("Marketable securities"),
    'treasury_assets': _lt("Treasury instruments"),
    'cash': _lt("Cash at bank and in hand"),
    'prepaid': _lt("Prepaid expenses"),
    'total_a2': _lt("TOTAL (II)"),
    'issue_costs': _lt("Loan issue costs to be spread (III)"),
    'redemption_premiums': _lt("Bond redemption premiums (IV)"),
    'conversion_assets': _lt("Translation differences - assets (V)"),
    'total_assets': _lt("TOTAL ASSETS (0 to V)"),
    'p_title': _lt("EQUITY AND LIABILITIES"),
    'p_equity': _lt("Equity"),
    'capital': _lt("Share capital or individual capital"),
    'premiums': _lt("Share, merger and contribution premiums"),
    'revaluation': _lt("Revaluation differences"),
    'equity_method': _lt("Equity method difference"),
    'p_reserves': _lt("Reserves"),
    'legal_reserve': _lt("Legal reserve"),
    'statutory_reserves': _lt("Statutory or contractual reserves"),
    'regulated_reserves': _lt("Regulated reserves"),
    'other_reserves': _lt("Other reserves"),
    'retained': _lt("Retained earnings"),
    'result': _lt("Profit or loss for the year"),
    'grants': _lt("Investment grants"),
    'regulated_provisions': _lt("Regulated provisions"),
    'total_p1': _lt("TOTAL (I)"),
    'other_equity': _lt("Other equity (I bis)"),
    'p_provisions': _lt("Provisions"),
    'provisions_risks': _lt("Provisions for risks"),
    'provisions_charges': _lt("Provisions for charges"),
    'total_p2': _lt("TOTAL (II)"),
    'p_debts': _lt("Liabilities"),
    'convertible_bonds': _lt("Convertible bonds"),
    'other_bonds': _lt("Other bonds"),
    'bank_debts': _lt("Bank borrowings and debts (incl. bank overdrafts)"),
    'other_borrowings': _lt("Other borrowings and financial debts"),
    'advances_received': _lt("Advances and down payments received on orders in progress"),
    'trade_payables': _lt("Trade payables and related accounts"),
    'tax_social': _lt("Tax and social security liabilities"),
    'fixed_asset_payables': _lt("Payables on fixed assets and related accounts"),
    'other_debts': _lt("Other liabilities"),
    'treasury_liabilities': _lt("Treasury instruments"),
    'deferred_income': _lt("Deferred income"),
    'total_p3': _lt("TOTAL (III)"),
    'conversion_liabilities': _lt("Translation differences - liabilities (IV)"),
    'total_liabilities': _lt("TOTAL EQUITY AND LIABILITIES (I to IV)"),
    'r_op_income': _lt("Operating income"),
    'sales_goods': _lt("Sales of goods for resale"),
    'sales_products': _lt("Sold production - goods"),
    'sales_services': _lt("Sold production - services"),
    'turnover': _lt("Net turnover"),
    'stored_production': _lt("Stored production"),
    'capitalised_production': _lt("Capitalised production"),
    'operating_grants': _lt("Operating grants"),
    'operating_reversals': _lt("Reversals of depreciation, impairment and provisions, expense transfers"),
    'other_income': _lt("Other income"),
    'total_r1': _lt("Total operating income (I)"),
    'r_op_expense': _lt("Operating expenses"),
    'purchases_goods': _lt("Purchases of goods for resale"),
    'stock_change_goods': _lt("Change in inventories (goods for resale)"),
    'purchases_materials': _lt("Purchases of raw materials and other supplies"),
    'stock_change_materials': _lt("Change in inventories (raw materials and supplies)"),
    'external_charges': _lt("Other purchases and external charges"),
    'taxes': _lt("Taxes, duties and similar payments"),
    'wages': _lt("Wages and salaries"),
    'social_charges': _lt("Social security charges"),
    'depreciation_fixed': _lt("Depreciation of fixed assets"),
    'impairment_fixed': _lt("Impairment of fixed assets"),
    'impairment_current': _lt("Impairment of current assets"),
    'operating_provisions': _lt("Provisions for risks and charges"),
    'other_expenses': _lt("Other expenses"),
    'total_r2': _lt("Total operating expenses (II)"),
    'operating_result': _lt("1 - OPERATING RESULT (I - II)"),
    'joint_profit': _lt("Share of profit allocated or loss transferred (III)"),
    'joint_loss': _lt("Share of loss borne or profit transferred (IV)"),
    'r_fin_income': _lt("Financial income"),
    'fin_participations': _lt("From participating interests"),
    'fin_securities': _lt("From other securities and receivables of fixed assets"),
    'fin_interest': _lt("Other interest and similar income"),
    'fin_reversals': _lt("Reversals of impairment and provisions, expense transfers"),
    'fin_exchange_gains': _lt("Positive exchange differences"),
    'fin_disposal_gains': _lt("Net income on disposals of marketable securities"),
    'total_r5': _lt("Total financial income (V)"),
    'r_fin_expense': _lt("Financial expenses"),
    'fin_allowances': _lt("Depreciation, impairment and provisions"),
    'fin_interest_expense': _lt("Interest and similar charges"),
    'fin_exchange_losses': _lt("Negative exchange differences"),
    'fin_disposal_losses': _lt("Net charges on disposals of marketable securities"),
    'total_r6': _lt("Total financial expenses (VI)"),
    'financial_result': _lt("2 - FINANCIAL RESULT (V - VI)"),
    'current_result': _lt("3 - CURRENT RESULT BEFORE TAX (I - II + III - IV + V - VI)"),
    'r_exc_income': _lt("Exceptional income"),
    'exc_management': _lt("On management operations"),
    'exc_capital': _lt("On capital operations"),
    'exc_reversals': _lt("Reversals of impairment and provisions, expense transfers"),
    'total_r7': _lt("Total exceptional income (VII)"),
    'r_exc_expense': _lt("Exceptional expenses"),
    'exc_management_expense': _lt("On management operations"),
    'exc_capital_expense': _lt("On capital operations"),
    'exc_allowances': _lt("Depreciation, impairment and provisions"),
    'total_r8': _lt("Total exceptional expenses (VIII)"),
    'exceptional_result': _lt("4 - EXCEPTIONAL RESULT (VII - VIII)"),
    'profit_sharing': _lt("Employee profit-sharing (IX)"),
    'income_tax': _lt("Income tax (X)"),
    'total_income': _lt("TOTAL INCOME (I + III + V + VII)"),
    'total_expenses': _lt("TOTAL EXPENSES (II + IV + VI + VIII + IX + X)"),
    'net_result': _lt("PROFIT OR LOSS (total income - total expenses)"),
    'operating_reversals_2025': _lt("Reversals of depreciation, impairment and provisions"),
    'fin_reversals_2025': _lt("Reversals of impairment and provisions"),
    'exc_income': _lt("Exceptional income (VII)"),
    'exc_expense': _lt("Exceptional expenses (VIII)"),
    'ca3_a': _lt("A. AMOUNT OF THE OPERATIONS CARRIED OUT"),
    'ca3_taxable': _lt("Taxable operations (excl. VAT)"),
    'A1': _lt("A1 - Sales, provision of services"),
    'A2': _lt("A2 - Other taxable operations"),
    'A3': _lt("A3 - Intra-Community purchases of services"),
    'A4': _lt("A4 - Imports (other than petroleum products)"),
    'A5': _lt("A5 - Releases from a tax suspension regime (other than petroleum products)"),
    'B1': _lt("B1 - Release for consumption of petroleum products"),
    'B2': _lt("B2 - Intra-Community acquisitions"),
    'B3': _lt("B3 - Supplies of electricity, natural gas, heat or cooling taxable in France"),
    'B4': _lt("B4 - Purchases from a taxable person not established in France"),
    'B5': _lt("B5 - Adjustments"),
    'ca3_exempt': _lt("Non-taxable operations"),
    'E1': _lt("E1 - Exports outside the EU"),
    'E2': _lt("E2 - Other non-taxable operations"),
    'E3': _lt("E3 - Distance sales taxable in another Member State"),
    'E4': _lt("E4 - Imports (other than petroleum products)"),
    'E5': _lt("E5 - Releases from a tax suspension regime (other than petroleum products)"),
    'E6': _lt("E6 - Imports placed under a tax suspension regime (other than petroleum products)"),
    'F1': _lt("F1 - Intra-Community acquisitions"),
    'F2': _lt("F2 - Intra-Community supplies to a taxable person"),
    'F3': _lt("F3 - Supplies of electricity, natural gas, heat or cooling not taxable in France"),
    'F4': _lt("F4 - Release for consumption of petroleum products"),
    'F5': _lt("F5 - Imports of petroleum products placed under a tax suspension regime"),
    'F6': _lt("F6 - Purchases free of tax"),
    'F7': _lt("F7 - Sales by a taxable person not established in France"),
    'F8': _lt("F8 - Adjustments"),
    'F9': _lt("F9 - Internal operations between members of a single taxable person"),
    'ca3_b': _lt("B. CALCULATION OF THE VAT TO PAY"),
    'ca3_gross': _lt("Gross VAT"),
    '08': _lt("08 - Standard rate 20 %"),
    '09': _lt("09 - Reduced rate 5.5 %"),
    '9B': _lt("9B - Reduced rate 10 %"),
    '10': _lt("10 - Standard rate 8.5 % (overseas departments)"),
    '11': _lt("11 - Reduced rate 2.1 %"),
    'T1': _lt("T1 - Operations in the overseas departments taxable at 1.75 %"),
    'T2': _lt("T2 - Operations in the overseas departments taxable at 1.05 %"),
    'T3': _lt("T3 - Operations in Corsica taxable at 10 %"),
    'T4': _lt("T4 - Operations in Corsica taxable at 2.1 %"),
    'T5': _lt("T5 - Operations in Corsica taxable at 0.9 %"),
    'T6': _lt("T6 - Operations in mainland France taxable at 2.1 %"),
    'T7': _lt("T7 - VAT withheld on copyright"),
    '13': _lt("13 - Former rates"),
    '14': _lt("14 - Operations taxable at a special rate"),
    'P1': _lt("P1 - Petroleum products, standard rate 20 %"),
    'P2': _lt("P2 - Petroleum products, reduced rate 13 %"),
    'I1': _lt("I1 - Imports, standard rate 20 %"),
    'I2': _lt("I2 - Imports, reduced rate 10 %"),
    'I3': _lt("I3 - Imports, reduced rate 8.5 %"),
    'I4': _lt("I4 - Imports, reduced rate 5.5 %"),
    'I5': _lt("I5 - Imports, reduced rate 2.1 %"),
    'I6': _lt("I6 - Imports, reduced rate 1.05 %"),
    '15': _lt("15 - Previously deducted VAT to be repaid"),
    '5B': _lt("5B - Amounts to add, including holiday pay instalment"),
    '16': _lt("16 - Total gross VAT due"),
    '17': _lt("17 - Of which VAT on intra-Community acquisitions"),
    '18': _lt("18 - Of which VAT on operations to Monaco"),
    'ca3_deductible': _lt("Deductible VAT"),
    '19': _lt("19 - Goods constituting fixed assets"),
    '20': _lt("20 - Other goods and services"),
    '21': _lt("21 - Other VAT to deduct"),
    '22': _lt("22 - Credit carried forward from line 27 of the previous return"),
    '2C': _lt("2C - Amounts to deduct, including holiday pay instalment"),
    '23': _lt("23 - Total deductible VAT"),
    '24': _lt("24 - Of which deductible VAT on imports"),
    '2E': _lt("2E - Of which deductible VAT on petroleum products"),
    'ca3_credit': _lt("Credit"),
    '25': _lt("25 - VAT credit (line 23 - line 16)"),
    '26': _lt("26 - Refund of credit claimed on form 3519"),
    'AA': _lt("AA - VAT credit transferred to the head of the group (3310-CA3G)"),
    '27': _lt("27 - Credit to carry forward (line 25 - line 26 - line AA)"),
    'ca3_due': _lt("Tax due"),
    'TD': _lt("TD - VAT due (line 16 - line 23)"),
    '28': _lt("28 - Net VAT due"),
    '29': _lt("29 - Similar taxes calculated on annex 3310-A-SD"),
    '32': _lt("32 - Total to pay (line 28 + line 29 + line Z5)"),
}


def _labelled(rows):
    """The rows with their label, by their key."""
    return [(row[0], row[1], LABELS[row[1]]) + tuple(row[3:]) for row in rows]


# ---------------------------------------------------------------------------------------------------------------
# Bilan
# ---------------------------------------------------------------------------------------------------------------
# (kind, key, label, level, extra): kind 'title' (a heading), 'line' (accounts), 'total' (extra: the lines and
# totals it adds up). The side of a line is the side of the table it sits in.

BILAN_ASSETS = _labelled([
    ('title', 'a_title', None, 0, None),
    ('line', 'capital_uncalled', None, 1, None),
    ('title', 'a_fixed', None, 1, None),
    ('title', 'a_intangible', None, 2, None),
    ('line', 'start_up', None, 3, None),
    ('line', 'development', None, 3, None),
    ('line', 'concessions', None,
     3, None),
    ('line', 'goodwill', None, 3, None),
    ('line', 'other_intangible', None, 3, None),
    ('line', 'intangible_progress', None, 3, None),
    ('line', 'intangible_advances', None, 3, None),
    ('title', 'a_tangible', None, 2, None),
    ('line', 'land', None, 3, None),
    ('line', 'buildings', None, 3, None),
    ('line', 'plant', None, 3, None),
    ('line', 'other_tangible', None, 3, None),
    ('line', 'tangible_progress', None, 3, None),
    ('line', 'tangible_advances', None, 3, None),
    ('title', 'a_financial', None, 2, None),
    ('line', 'participations', None, 3, None),
    ('line', 'participation_receivables', None, 3, None),
    ('line', 'other_securities', None, 3, None),
    ('line', 'loans', None, 3, None),
    ('line', 'other_financial', None, 3, None),
    ('total', 'total_a1', None, 1, (
        'start_up', 'development', 'concessions', 'goodwill', 'other_intangible', 'intangible_progress',
        'intangible_advances', 'land', 'buildings', 'plant', 'other_tangible', 'tangible_progress',
        'tangible_advances', 'participations', 'participation_receivables', 'other_securities', 'loans',
        'other_financial')),
    ('title', 'a_current', None, 1, None),
    ('title', 'a_stocks', None, 2, None),
    ('line', 'raw_materials', None, 3, None),
    ('line', 'wip_goods', None, 3, None),
    ('line', 'wip_services', None, 3, None),
    ('line', 'finished_goods', None, 3, None),
    ('line', 'merchandise', None, 3, None),
    ('line', 'advances_paid', None, 2, None),
    ('title', 'a_receivables', None, 2, None),
    ('line', 'trade_receivables', None, 3, None),
    ('line', 'other_receivables', None, 3, None),
    ('line', 'capital_called', None, 3, None),
    ('line', 'securities', None, 2, None),
    ('line', 'treasury_assets', None, 2, None),
    ('line', 'cash', None, 2, None),
    ('line', 'prepaid', None, 2, None),
    ('total', 'total_a2', None, 1, (
        'raw_materials', 'wip_goods', 'wip_services', 'finished_goods', 'merchandise', 'advances_paid',
        'trade_receivables', 'other_receivables', 'capital_called', 'securities', 'treasury_assets', 'cash',
        'prepaid')),
    ('line', 'issue_costs', None, 1, None),
    ('line', 'redemption_premiums', None, 1, None),
    ('line', 'conversion_assets', None, 1, None),
    ('total', 'total_assets', None, 0, (
        'capital_uncalled', 'total_a1', 'total_a2', 'issue_costs', 'redemption_premiums', 'conversion_assets')),
])

BILAN_LIABILITIES = _labelled([
    ('title', 'p_title', None, 0, None),
    ('title', 'p_equity', None, 1, None),
    ('line', 'capital', None, 2, None),
    ('line', 'premiums', None, 2, None),
    ('line', 'revaluation', None, 2, None),
    ('line', 'equity_method', None, 2, None),
    ('title', 'p_reserves', None, 2, None),
    ('line', 'legal_reserve', None, 3, None),
    ('line', 'statutory_reserves', None, 3, None),
    ('line', 'regulated_reserves', None, 3, None),
    ('line', 'other_reserves', None, 3, None),
    ('line', 'retained', None, 2, None),
    ('line', 'result', None, 2, None),
    ('line', 'grants', None, 2, None),
    ('line', 'regulated_provisions', None, 2, None),
    ('total', 'total_p1', None, 1, (
        'capital', 'premiums', 'revaluation', 'equity_method', 'legal_reserve', 'statutory_reserves',
        'regulated_reserves', 'other_reserves', 'retained', 'result', 'grants', 'regulated_provisions')),
    ('line', 'other_equity', None, 1, None),
    ('title', 'p_provisions', None, 1, None),
    ('line', 'provisions_risks', None, 2, None),
    ('line', 'provisions_charges', None, 2, None),
    ('total', 'total_p2', None, 1, ('provisions_risks', 'provisions_charges')),
    ('title', 'p_debts', None, 1, None),
    ('line', 'convertible_bonds', None, 2, None),
    ('line', 'other_bonds', None, 2, None),
    ('line', 'bank_debts', None, 2, None),
    ('line', 'other_borrowings', None, 2, None),
    ('line', 'advances_received', None, 2, None),
    ('line', 'trade_payables', None, 2, None),
    ('line', 'tax_social', None, 2, None),
    ('line', 'fixed_asset_payables', None, 2, None),
    ('line', 'other_debts', None, 2, None),
    ('line', 'treasury_liabilities', None, 2, None),
    ('line', 'deferred_income', None, 2, None),
    ('total', 'total_p3', None, 1, (
        'convertible_bonds', 'other_bonds', 'bank_debts', 'other_borrowings', 'advances_received',
        'trade_payables', 'tax_social', 'fixed_asset_payables', 'other_debts', 'treasury_liabilities',
        'deferred_income')),
    ('line', 'conversion_liabilities', None, 1, None),
    ('total', 'total_liabilities', None, 0, (
        'total_p1', 'other_equity', 'total_p2', 'total_p3', 'conversion_liabilities')),
])

ASSET_LINES = {row[1] for row in BILAN_ASSETS if row[0] == 'line'}
LIABILITY_LINES = {row[1] for row in BILAN_LIABILITIES if row[0] == 'line'}

# where the balance of an account goes, by the longest prefix of its code: a line for any balance, or
# (line of a debit balance, line of a credit balance) for the accounts that change side with their balance.
# ':A' puts the amount in the depreciation column of an asset line (accounts 28, 29, 39, 49, 59).
BILAN_RULES = {
    # class 1: equity, provisions, borrowings
    '10': 'capital', '101': 'capital', '108': 'capital', '109': 'capital_uncalled',
    '104': 'premiums', '105': 'revaluation', '107': 'equity_method',
    '106': 'other_reserves', '1061': 'legal_reserve', '1062': 'regulated_reserves',
    '1063': 'statutory_reserves', '1064': 'regulated_reserves', '1068': 'other_reserves',
    '11': 'retained', '12': 'result', '13': 'grants', '14': 'regulated_provisions',
    '15': 'provisions_charges', '151': 'provisions_risks',
    '16': 'other_borrowings', '161': 'convertible_bonds', '163': 'other_bonds', '164': 'bank_debts',
    '1671': 'other_equity', '1674': 'other_equity', '169': 'redemption_premiums',
    '17': 'other_borrowings', '18': ('other_receivables', 'other_debts'),
    '1': 'other_borrowings',
    # class 2: fixed assets, their depreciation (28) and impairment (29)
    '20': 'other_intangible', '201': 'start_up', '203': 'development', '205': 'concessions',
    '206': 'goodwill', '207': 'goodwill', '208': 'other_intangible',
    '21': 'other_tangible', '211': 'land', '212': 'land', '213': 'buildings', '214': 'buildings',
    '215': 'plant', '218': 'other_tangible', '22': 'other_tangible',
    '23': 'tangible_progress', '231': 'tangible_progress', '232': 'intangible_progress',
    '237': 'intangible_advances', '238': 'tangible_advances',
    '26': 'participations', '261': 'participations', '266': 'participations', '269': 'participations',
    '267': 'participation_receivables', '268': 'participation_receivables',
    '27': 'other_financial', '271': 'other_securities', '272': 'other_securities', '273': 'other_securities',
    '277': 'other_securities', '279': 'other_securities', '274': 'loans', '275': 'other_financial',
    '276': 'other_financial',
    '28': 'other_tangible:A', '280': 'other_intangible:A', '2801': 'start_up:A', '2803': 'development:A',
    '2805': 'concessions:A', '2807': 'goodwill:A', '2808': 'other_intangible:A',
    '281': 'other_tangible:A', '2811': 'land:A', '2812': 'land:A', '2813': 'buildings:A', '2814': 'buildings:A',
    '2815': 'plant:A', '2818': 'other_tangible:A', '282': 'other_tangible:A',
    '29': 'other_financial:A', '290': 'other_intangible:A', '2905': 'concessions:A', '2906': 'goodwill:A',
    '2907': 'goodwill:A', '2908': 'other_intangible:A', '291': 'other_tangible:A', '2911': 'land:A',
    '292': 'other_tangible:A', '293': 'tangible_progress:A', '2931': 'tangible_progress:A',
    '2932': 'intangible_progress:A', '296': 'participations:A', '2961': 'participations:A',
    '2966': 'participations:A', '2967': 'participation_receivables:A', '2968': 'participation_receivables:A',
    '297': 'other_financial:A', '2971': 'other_securities:A', '2972': 'other_securities:A',
    '2973': 'other_securities:A', '2974': 'loans:A', '2975': 'other_financial:A', '2976': 'other_financial:A',
    '2': 'other_tangible',
    # class 3: inventories and their impairment (39)
    '3': 'merchandise', '31': 'raw_materials', '32': 'raw_materials', '33': 'wip_goods', '34': 'wip_services',
    '35': 'finished_goods', '37': 'merchandise',
    '39': 'merchandise:A', '391': 'raw_materials:A', '392': 'raw_materials:A', '393': 'wip_goods:A',
    '394': 'wip_services:A', '395': 'finished_goods:A', '397': 'merchandise:A',
    # class 4: third parties, on the side of their balance
    '4': ('other_receivables', 'other_debts'),
    '40': ('other_receivables', 'trade_payables'),
    '404': ('other_receivables', 'fixed_asset_payables'), '405': ('other_receivables', 'fixed_asset_payables'),
    '4084': ('other_receivables', 'fixed_asset_payables'),
    '409': ('other_receivables', 'other_debts'), '4091': ('advances_paid', 'other_debts'),
    '41': ('trade_receivables', 'other_debts'),
    '419': ('other_receivables', 'other_debts'), '4191': ('other_receivables', 'advances_received'),
    '42': ('other_receivables', 'tax_social'), '426': ('other_receivables', 'other_borrowings'),
    '43': ('other_receivables', 'tax_social'),
    '44': ('other_receivables', 'tax_social'),
    '45': ('other_receivables', 'other_borrowings'), '4562': 'capital_called',
    '457': ('other_receivables', 'other_debts'),
    '46': ('other_receivables', 'other_debts'),
    '47': ('other_receivables', 'other_debts'), '476': 'conversion_assets', '477': 'conversion_liabilities',
    '481': 'issue_costs', '486': 'prepaid', '487': 'deferred_income', '488': ('prepaid', 'deferred_income'),
    '49': 'other_receivables:A', '491': 'trade_receivables:A',
    # class 5: cash, overdrafts and marketable securities
    '5': ('cash', 'bank_debts'),
    '50': 'securities', '509': ('other_receivables', 'other_debts'),
    '51': ('cash', 'bank_debts'), '519': ('cash', 'bank_debts'), '5181': ('cash', 'other_borrowings'),
    '52': ('treasury_assets', 'treasury_liabilities'),
    '53': ('cash', 'other_debts'), '54': ('cash', 'other_debts'), '58': ('cash', 'other_debts'),
    '59': 'securities:A',
}

# an account out of the chart (no prefix above) sits on the side of its balance
BILAN_UNKNOWN = ('other_receivables', 'other_debts')


def longest_prefix(code, rules):
    """The rule of the longest prefix of ``code`` in ``rules``, or None."""
    for size in range(len(code or ''), 0, -1):
        rule = rules.get(code[:size])
        if rule is not None:
            return rule
    return None


def bilan_target(code, balance):
    """(line, column, known) of a balance (debit - credit) of the account ``code`` in the Bilan: column 'gross'
    or 'depreciation' for an asset line, 'amount' for a liability line; known is False for an account out of the
    chart of accounts. The earnings (classes 6 and 7) are not placed here (see the report)."""
    rule = longest_prefix(code, BILAN_RULES)
    known = rule is not None
    if rule is None:
        rule = BILAN_UNKNOWN
    if isinstance(rule, tuple):
        rule = rule[0] if balance >= 0 else rule[1]
    line, _sep, column = rule.partition(':')
    if line in LIABILITY_LINES:
        return line, 'amount', known
    return line, 'depreciation' if column == 'A' else 'gross', known


# ---------------------------------------------------------------------------------------------------------------
# Compte de resultat (by nature)
# ---------------------------------------------------------------------------------------------------------------
# kind 'line' (extra: 1 for an income line, the credit printed positive; -1 for an expense line), 'total' (extra:
# [(sign, key)]), 'title'.

INCOME_STATEMENT = _labelled([
    ('title', 'r_op_income', None, 0, None),
    ('line', 'sales_goods', None, 1, 1),
    ('line', 'sales_products', None, 1, 1),
    ('line', 'sales_services', None, 1, 1),
    ('total', 'turnover', None, 1, [(1, 'sales_goods'), (1, 'sales_products'),
                                                   (1, 'sales_services')]),
    ('line', 'stored_production', None, 1, 1),
    ('line', 'capitalised_production', None, 1, 1),
    ('line', 'operating_grants', None, 1, 1),
    ('line', 'operating_reversals', None,
     1, 1),
    ('line', 'other_income', None, 1, 1),
    ('total', 'total_r1', None, 0, [
        (1, 'turnover'), (1, 'stored_production'), (1, 'capitalised_production'), (1, 'operating_grants'),
        (1, 'operating_reversals'), (1, 'other_income')]),
    ('title', 'r_op_expense', None, 0, None),
    ('line', 'purchases_goods', None, 1, -1),
    ('line', 'stock_change_goods', None, 1, -1),
    ('line', 'purchases_materials', None, 1, -1),
    ('line', 'stock_change_materials', None, 1, -1),
    ('line', 'external_charges', None, 1, -1),
    ('line', 'taxes', None, 1, -1),
    ('line', 'wages', None, 1, -1),
    ('line', 'social_charges', None, 1, -1),
    ('line', 'depreciation_fixed', None, 1, -1),
    ('line', 'impairment_fixed', None, 1, -1),
    ('line', 'impairment_current', None, 1, -1),
    ('line', 'operating_provisions', None, 1, -1),
    ('line', 'other_expenses', None, 1, -1),
    ('total', 'total_r2', None, 0, [
        (1, 'purchases_goods'), (1, 'stock_change_goods'), (1, 'purchases_materials'),
        (1, 'stock_change_materials'), (1, 'external_charges'), (1, 'taxes'), (1, 'wages'), (1, 'social_charges'),
        (1, 'depreciation_fixed'), (1, 'impairment_fixed'), (1, 'impairment_current'),
        (1, 'operating_provisions'), (1, 'other_expenses')]),
    ('total', 'operating_result', None, 0, [(1, 'total_r1'), (-1, 'total_r2')]),
    ('line', 'joint_profit', None, 0, 1),
    ('line', 'joint_loss', None, 0, -1),
    ('title', 'r_fin_income', None, 0, None),
    ('line', 'fin_participations', None, 1, 1),
    ('line', 'fin_securities', None, 1, 1),
    ('line', 'fin_interest', None, 1, 1),
    ('line', 'fin_reversals', None, 1, 1),
    ('line', 'fin_exchange_gains', None, 1, 1),
    ('line', 'fin_disposal_gains', None, 1, 1),
    ('total', 'total_r5', None, 0, [
        (1, 'fin_participations'), (1, 'fin_securities'), (1, 'fin_interest'), (1, 'fin_reversals'),
        (1, 'fin_exchange_gains'), (1, 'fin_disposal_gains')]),
    ('title', 'r_fin_expense', None, 0, None),
    ('line', 'fin_allowances', None, 1, -1),
    ('line', 'fin_interest_expense', None, 1, -1),
    ('line', 'fin_exchange_losses', None, 1, -1),
    ('line', 'fin_disposal_losses', None, 1, -1),
    ('total', 'total_r6', None, 0, [
        (1, 'fin_allowances'), (1, 'fin_interest_expense'), (1, 'fin_exchange_losses'),
        (1, 'fin_disposal_losses')]),
    ('total', 'financial_result', None, 0, [(1, 'total_r5'), (-1, 'total_r6')]),
    ('total', 'current_result', None, 0, [
        (1, 'operating_result'), (1, 'joint_profit'), (-1, 'joint_loss'), (1, 'financial_result')]),
    ('title', 'r_exc_income', None, 0, None),
    ('line', 'exc_management', None, 1, 1),
    ('line', 'exc_capital', None, 1, 1),
    ('line', 'exc_reversals', None, 1, 1),
    ('total', 'total_r7', None, 0, [
        (1, 'exc_management'), (1, 'exc_capital'), (1, 'exc_reversals')]),
    ('title', 'r_exc_expense', None, 0, None),
    ('line', 'exc_management_expense', None, 1, -1),
    ('line', 'exc_capital_expense', None, 1, -1),
    ('line', 'exc_allowances', None, 1, -1),
    ('total', 'total_r8', None, 0, [
        (1, 'exc_management_expense'), (1, 'exc_capital_expense'), (1, 'exc_allowances')]),
    ('total', 'exceptional_result', None, 0, [
        (1, 'total_r7'), (-1, 'total_r8')]),
    ('line', 'profit_sharing', None, 0, -1),
    ('line', 'income_tax', None, 0, -1),
    ('total', 'total_income', None, 0, [
        (1, 'total_r1'), (1, 'joint_profit'), (1, 'total_r5'), (1, 'total_r7')]),
    ('total', 'total_expenses', None, 0, [
        (1, 'total_r2'), (1, 'joint_loss'), (1, 'total_r6'), (1, 'total_r8'), (1, 'profit_sharing'),
        (1, 'income_tax')]),
    ('total', 'net_result', None, 0, [
        (1, 'total_income'), (-1, 'total_expenses')]),
])

INCOME_RULES = {
    # class 7
    '7': 'other_income',
    '70': 'sales_services', '701': 'sales_products', '702': 'sales_products', '703': 'sales_products',
    '704': 'sales_services', '705': 'sales_services', '706': 'sales_services', '708': 'sales_services',
    '707': 'sales_goods', '709': 'sales_services', '7091': 'sales_products', '7092': 'sales_products',
    '7093': 'sales_products', '7097': 'sales_goods',
    '71': 'stored_production', '72': 'capitalised_production', '74': 'operating_grants',
    '75': 'other_income', '755': 'joint_profit',
    '76': 'fin_interest', '761': 'fin_participations', '762': 'fin_securities', '766': 'fin_exchange_gains',
    '767': 'fin_disposal_gains',
    '77': 'exc_management', '771': 'exc_management', '775': 'exc_capital', '777': 'exc_capital',
    '778': 'exc_capital',
    '78': 'operating_reversals', '781': 'operating_reversals', '786': 'fin_reversals', '787': 'exc_reversals',
    '79': 'operating_reversals', '791': 'operating_reversals', '796': 'fin_reversals', '797': 'exc_reversals',
    # class 6
    '6': 'other_expenses',
    '60': 'external_charges', '601': 'purchases_materials', '602': 'purchases_materials',
    '603': 'stock_change_materials', '6037': 'stock_change_goods', '607': 'purchases_goods',
    '6081': 'purchases_materials', '6082': 'purchases_materials', '6087': 'purchases_goods',
    '6091': 'purchases_materials', '6092': 'purchases_materials', '6097': 'purchases_goods',
    '61': 'external_charges', '62': 'external_charges', '63': 'taxes',
    '64': 'wages', '645': 'social_charges', '646': 'social_charges', '647': 'social_charges',
    '65': 'other_expenses', '655': 'joint_loss',
    '66': 'fin_interest_expense', '666': 'fin_exchange_losses', '667': 'fin_disposal_losses',
    '67': 'exc_management_expense', '671': 'exc_management_expense', '675': 'exc_capital_expense',
    '678': 'exc_capital_expense',
    '68': 'depreciation_fixed', '6811': 'depreciation_fixed', '6812': 'depreciation_fixed',
    '6815': 'operating_provisions', '6816': 'impairment_fixed', '6817': 'impairment_current',
    '686': 'fin_allowances', '687': 'exc_allowances',
    '69': 'income_tax', '691': 'profit_sharing',
}

INCOME_LINES = {row[1]: row[4] for row in INCOME_STATEMENT if row[0] == 'line'}

# ---------------------------------------------------------------------------------------------------------------
# Compte de resultat of the fiscal years beginning on or after 1 January 2025 (ANC regulation 2022-06)
# ---------------------------------------------------------------------------------------------------------------
# The disposals of fixed assets (757/657) and the investment grants released to profit or loss (747) are operating
# items, the expense transfers (class 79) are gone, and the exceptional income and expenses (major and unusual
# events only) are two lines. The accounts of the former chart (775, 675, 777, 79...) are placed as the regulation
# asks for the comparative year: on the line of their new account.

REFORM_2025 = '2025'
REFORM_2025_START = (2025, 1, 1)

# the lines of the layout before 2025 that the reform replaces
_EXCEPTIONAL_2014 = {'r_exc_income', 'exc_management', 'exc_capital', 'exc_reversals', 'r_exc_expense',
                     'exc_management_expense', 'exc_capital_expense', 'exc_allowances'}
_RENAMED_2025 = {'operating_reversals': 'operating_reversals_2025', 'fin_reversals': 'fin_reversals_2025',
                 'total_r7': 'exc_income', 'total_r8': 'exc_expense'}


def _income_statement_2025():
    rows = []
    for kind, key, _label, level, extra in INCOME_STATEMENT:
        if key in _EXCEPTIONAL_2014:
            continue
        if key == 'total_r7':
            kind, level, extra = 'line', 0, 1
        elif key == 'total_r8':
            kind, level, extra = 'line', 0, -1
        elif kind == 'total':
            extra = [(sign, _RENAMED_2025.get(item, item)) for sign, item in extra]
        key = _RENAMED_2025.get(key, key)
        rows.append((kind, key, LABELS[key], level, extra))
    return rows


INCOME_STATEMENT_2025 = _income_statement_2025()

INCOME_RULES_2025 = {
    **{prefix: _RENAMED_2025.get(line, line) for prefix, line in INCOME_RULES.items()
       if prefix[:2] not in ('67', '77', '79')},
    # operating: disposals of fixed assets and investment grants released (former 775, 675, 777)
    '775': 'other_income', '675': 'other_expenses', '777': 'operating_grants',
    # disposals of financial assets (former 7756, 6756): with the financial disposals of 7671/6671
    '7756': 'fin_disposal_gains', '6756': 'fin_disposal_losses',
    # exceptional: one line each, the exceptional allowances and reversals (687, 787) included
    '67': 'exc_expense', '687': 'exc_expense', '77': 'exc_income', '787': 'exc_income',
    # the former expense transfers
    '79': 'other_income', '791': 'other_income', '796': 'fin_interest', '797': 'exc_income',
}

INCOME_LINES_2025 = {row[1]: row[4] for row in INCOME_STATEMENT_2025 if row[0] == 'line'}

# the layouts of the Compte de resultat: (rows, rules, lines with their side)
INCOME_LAYOUTS = {
    False: (INCOME_STATEMENT, INCOME_RULES, INCOME_LINES),
    REFORM_2025: (INCOME_STATEMENT_2025, INCOME_RULES_2025, INCOME_LINES_2025),
}


def income_target(code, layout=False):
    """(line, known) of the account ``code`` in the Compte de resultat of ``layout`` (False: before 2025); None for
    a line when the code is not one of classes 6 and 7."""
    rule = longest_prefix(code, INCOME_LAYOUTS[layout][1])
    return rule, rule is not None


# ---------------------------------------------------------------------------------------------------------------
# CA3 (3310-CA3): the lines of the form, with the codes of the lines of the French tax report of Odoo
# (l10n_fr_account.tax_report) giving the base and the tax
# ---------------------------------------------------------------------------------------------------------------
# (kind, key, label, level, base code, tax code, always shown)

CA3 = _labelled([
    ('title', 'ca3_a', None, 0, None, None, False),
    ('title', 'ca3_taxable', None, 1, None, None, False),
    ('line', 'A1', None, 2, 'box_A1', None, True),
    ('line', 'A2', None, 2, 'box_A2', None, False),
    ('line', 'A3', None, 2, 'box_A3', None, False),
    ('line', 'A4', None, 2, 'box_A4', None, False),
    ('line', 'A5', None, 2,
     'box_A5', None, False),
    ('line', 'B1', None, 2, 'box_B1', None, False),
    ('line', 'B2', None, 2, 'box_B2', None, True),
    ('line', 'B3', None, 2,
     'box_B3', None, False),
    ('line', 'B4', None, 2, 'box_B4', None,
     False),
    ('line', 'B5', None, 2, 'box_B5', None, False),
    ('title', 'ca3_exempt', None, 1, None, None, False),
    ('line', 'E1', None, 2, 'box_E1', None, False),
    ('line', 'E2', None, 2, 'box_E2', None, False),
    ('line', 'E3', None, 2, 'box_E3', None, False),
    ('line', 'E4', None, 2, 'box_E4', None, False),
    ('line', 'E5', None, 2,
     'box_E5', None, False),
    ('line', 'E6', None, 2,
     'box_E6', None, False),
    ('line', 'F1', None, 2, 'box_F1', None, False),
    ('line', 'F2', None, 2, 'box_F2', None, False),
    ('line', 'F3', None, 2,
     'box_F3', None, False),
    ('line', 'F4', None, 2, 'box_F4', None, False),
    ('line', 'F5', None, 2, 'box_F5',
     None, False),
    ('line', 'F6', None, 2, 'box_F6', None, False),
    ('line', 'F7', None, 2, 'box_F7', None, False),
    ('line', 'F8', None, 2, 'box_7B', None, False),
    ('line', 'F9', None, 2, 'box_F9', None,
     False),
    ('title', 'ca3_b', None, 0, None, None, False),
    ('title', 'ca3_gross', None, 1, None, None, False),
    ('line', '08', None, 2, 'box_08_base', 'box_08_taxe', True),
    ('line', '09', None, 2, 'box_09_base', 'box_09_taxe', True),
    ('line', '9B', None, 2, 'box_9B_base', 'box_9B_taxe', True),
    ('line', '10', None, 2, 'box_10_base', 'box_10_taxe', False),
    ('line', '11', None, 2, 'box_11_base', 'box_11_taxe', False),
    ('line', 'T1', None, 2, 'box_T1_base',
     'box_T1_taxe', False),
    ('line', 'T2', None, 2, 'box_T2_base',
     'box_T2_taxe', False),
    ('line', 'T3', None, 2, 'box_T3_base', 'box_T3_taxe', False),
    ('line', 'T4', None, 2, 'box_T4_base', 'box_T4_taxe', False),
    ('line', 'T5', None, 2, 'box_T5_base', 'box_T5_taxe', False),
    ('line', 'T6', None, 2, 'box_T6_base', 'box_T6_taxe',
     False),
    ('line', 'T7', None, 2, 'box_T7_base', 'box_T7_taxe', False),
    ('line', '13', None, 2, 'box_13_base', 'box_13_taxe', False),
    ('line', '14', None, 2, 'box_14_base', 'box_14_taxe', False),
    ('line', 'P1', None, 2, 'box_P1_base', 'box_P1_taxe', False),
    ('line', 'P2', None, 2, 'box_P2_base', 'box_P2_taxe', False),
    ('line', 'I1', None, 2, 'box_I1_base', 'box_I1_taxe', False),
    ('line', 'I2', None, 2, 'box_I2_base', 'box_I2_taxe', False),
    ('line', 'I3', None, 2, 'box_I3_base', 'box_I3_taxe', False),
    ('line', 'I4', None, 2, 'box_I4_base', 'box_I4_taxe', False),
    ('line', 'I5', None, 2, 'box_I5_base', 'box_I5_taxe', False),
    ('line', 'I6', None, 2, 'box_I6_base', 'box_I6_taxe', False),
    ('line', '15', None, 2, None, 'box_15', False),
    ('line', '5B', None, 2, None, 'box_5B', False),
    ('total', '16', None, 1, None, 'box_16', True),
    ('line', '17', None, 2, None, 'box_17', False),
    ('line', '18', None, 2, None, 'box_18', False),
    ('title', 'ca3_deductible', None, 1, None, None, False),
    ('line', '19', None, 2, None, 'box_19', True),
    ('line', '20', None, 2, None, 'box_20', True),
    ('line', '21', None, 2, None, 'box_21', False),
    ('line', '22', None, 2, None, 'box_22',
     False),
    ('line', '2C', None, 2, None, 'box_2C', False),
    ('total', '23', None, 1, None, 'box_23', True),
    ('line', '24', None, 2, None, 'box_24', False),
    ('line', '2E', None, 2, None, 'box_2E', False),
    ('title', 'ca3_credit', None, 1, None, None, False),
    ('total', '25', None, 2, None, 'box_25', True),
    ('line', '26', None, 2, None, 'box_26_external', False),
    ('line', 'AA', None, 2, None, 'box_AA',
     False),
    ('total', '27', None, 2, None, 'box_27', True),
    ('title', 'ca3_due', None, 1, None, None, False),
    ('total', 'TD', None, 2, None, 'box_TD', True),
    ('total', '28', None, 2, None, 'box_28', True),
    ('line', '29', None, 2, None, 'box_29', False),
    ('total', '32', None, 1, None, 'box_32', True),
])
