"""Schedule III of the Companies Act 2013 as data: the categories an account can be mapped to, where the accounts
of the Indian charts of accounts of Odoo (l10n_in, charts 'in' and 'in_sch3') go, and the lines of the Balance
Sheet and of the Statement of Profit and Loss in Division I (Accounting Standards) and Division II (Ind AS).

Nothing here reads the database: the reports give the balances, these tables say where they go.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

DIVISIONS = ('div1', 'div2')

# ---------------------------------------------------------------------------------------------------------------
# Categories: what an account is, in Schedule III terms. A category lands on a line of each Division.
# ---------------------------------------------------------------------------------------------------------------

CATEGORY_LABELS = {
    # equity
    'share_capital': _lt("Share capital"),
    'other_equity': _lt("Reserves and surplus (other equity)"),
    'share_warrants': _lt("Money received against share warrants"),
    'share_application': _lt("Share application money pending allotment"),
    # non-current liabilities
    'lt_borrowings': _lt("Borrowings, non-current"),
    'lt_lease': _lt("Lease liabilities, non-current"),
    'nc_trade_payables': _lt("Trade payables, non-current (MSME by vendor)"),
    'nc_trade_payables_msme': _lt("Trade payables, non-current: micro and small enterprises"),
    'nc_trade_payables_other': _lt("Trade payables, non-current: other creditors"),
    'nc_other_financial_liab': _lt("Other financial liabilities, non-current"),
    'deferred_tax_liab': _lt("Deferred tax liabilities (net)"),
    'lt_provisions': _lt("Provisions, non-current"),
    'other_nc_liab': _lt("Other non-current liabilities"),
    # current liabilities
    'st_borrowings': _lt("Borrowings, current"),
    'st_lease': _lt("Lease liabilities, current"),
    'trade_payables': _lt("Trade payables (MSME by vendor)"),
    'trade_payables_msme': _lt("Trade payables: micro and small enterprises"),
    'trade_payables_other': _lt("Trade payables: other creditors"),
    'c_other_financial_liab': _lt("Other financial liabilities, current"),
    'other_current_liab': _lt("Other current liabilities"),
    'st_provisions': _lt("Provisions, current"),
    'current_tax_liab': _lt("Current tax liabilities (net)"),
    # non-current assets
    'ppe': _lt("Property, plant and equipment"),
    'cwip': _lt("Capital work-in-progress"),
    'investment_property': _lt("Investment property"),
    'goodwill': _lt("Goodwill"),
    'intangibles': _lt("Other intangible assets"),
    'intangible_dev': _lt("Intangible assets under development"),
    'biological': _lt("Biological assets other than bearer plants"),
    'nc_investments': _lt("Investments, non-current"),
    'nc_trade_receivables': _lt("Trade receivables, non-current"),
    'nc_loans': _lt("Loans, non-current"),
    'nc_other_financial': _lt("Other financial assets, non-current (deposits)"),
    'deferred_tax_assets': _lt("Deferred tax assets (net)"),
    'capital_advances': _lt("Capital advances"),
    'other_nc_assets': _lt("Other non-current assets"),
    # current assets
    'c_investments': _lt("Investments, current"),
    'inventories': _lt("Inventories"),
    'trade_receivables': _lt("Trade receivables"),
    'cash': _lt("Cash and cash equivalents"),
    'other_bank_balances': _lt("Bank balances other than cash and cash equivalents"),
    'c_loans': _lt("Loans, current"),
    'c_other_financial': _lt("Other financial assets, current (deposits)"),
    'c_advances': _lt("Advances, prepaid expenses and balances with authorities"),
    'current_tax_assets': _lt("Current tax assets (net)"),
    'other_current_assets': _lt("Other current assets"),
    # statement of profit and loss
    'revenue': _lt("Revenue from operations"),
    'other_income': _lt("Other income"),
    'interest_income': _lt("Other income: interest"),
    'dividend_income': _lt("Other income: dividends"),
    'materials': _lt("Cost of materials consumed"),
    'purchases_stock': _lt("Purchases of stock-in-trade"),
    'inventory_change': _lt("Changes in inventories"),
    'employee': _lt("Employee benefits expense"),
    'finance': _lt("Finance costs"),
    'depreciation': _lt("Depreciation and amortisation expense"),
    'other_expenses': _lt("Other expenses"),
    'exceptional': _lt("Exceptional items"),
    'extraordinary': _lt("Extraordinary items"),
    'current_tax': _lt("Current tax"),
    'deferred_tax': _lt("Deferred tax"),
    'oci_items': _lt("Other comprehensive income: not reclassified to profit or loss"),
    'oci_reclass': _lt("Other comprehensive income: reclassified to profit or loss"),
}

PL_CATEGORIES = ('revenue', 'other_income', 'interest_income', 'dividend_income', 'materials', 'purchases_stock',
                 'inventory_change', 'employee', 'finance', 'depreciation', 'other_expenses', 'exceptional',
                 'extraordinary', 'current_tax', 'deferred_tax', 'oci_items', 'oci_reclass')
BS_CATEGORIES = tuple(key for key in CATEGORY_LABELS if key not in PL_CATEGORIES)

ASSET_CATEGORIES = ('ppe', 'cwip', 'investment_property', 'goodwill', 'intangibles', 'intangible_dev', 'biological',
                    'nc_investments', 'nc_trade_receivables', 'nc_loans', 'nc_other_financial', 'deferred_tax_assets',
                    'capital_advances', 'other_nc_assets', 'c_investments', 'inventories', 'trade_receivables', 'cash',
                    'other_bank_balances', 'c_loans', 'c_other_financial', 'c_advances', 'current_tax_assets',
                    'other_current_assets')

# the trade payables are split on the face of the Balance Sheet: dues of micro and small enterprises, of others
TRADE_PAYABLES = {
    'trade_payables': ('tp_msme', 'tp_other'),
    'trade_payables_msme': ('tp_msme', 'tp_msme'),
    'trade_payables_other': ('tp_other', 'tp_other'),
    'nc_trade_payables': ('nc_tp_msme', 'nc_tp_other'),
    'nc_trade_payables_msme': ('nc_tp_msme', 'nc_tp_msme'),
    'nc_trade_payables_other': ('nc_tp_other', 'nc_tp_other'),
}
TRADE_RECEIVABLES = ('trade_receivables', 'nc_trade_receivables')

# a category that changes side with its balance: (category of a debit balance, category of a credit balance)
SIDES = {
    'cash': ('cash', 'st_borrowings'),
    'other_bank_balances': ('other_bank_balances', 'st_borrowings'),
    'trade_receivables': ('trade_receivables', 'other_current_liab'),
    'nc_trade_receivables': ('nc_trade_receivables', 'other_nc_liab'),
}
for _key in TRADE_PAYABLES:
    SIDES[_key] = ('other_nc_assets' if _key.startswith('nc_') else 'c_advances', _key)

# ---------------------------------------------------------------------------------------------------------------
# Where the accounts of the Indian charts of Odoo go, by the template id of the account (the part of its xml id
# after the company), then by its Schedule III tag, then by the template id of its parent account (the heads of
# the chart 'in_sch3'), and last by its type.
# ---------------------------------------------------------------------------------------------------------------


def _rules(**groups):
    return {template: category for category, templates in groups.items() for template in templates.split()}


TEMPLATE_RULES = _rules(
    share_capital='p10000000 p1111 p10000001',
    other_equity='p10100000 p10100050 p10100100 p10100150 p10100200 p10100250 p10100300 p10100350 p1112',
    share_warrants='p10200000',
    share_application='p11000000',
    lt_borrowings='p12000000 p12000050 p12000100 p12000101 p12000150 p12000151 p12000200 p12000250 p12000300 '
                  'p12000350 p12000400 p12000450 p12000500 p12000550 p12000700 p12000750',
    lt_lease='p12000600 p12000650',
    deferred_tax_liab='p12100000',
    nc_trade_payables_msme='p12200000',
    nc_trade_payables_other='p12200050',
    other_nc_liab='p12200100 p12200101',
    lt_provisions='p12300000 p12300050',
    st_borrowings='p13000000 p13000050 p13000100 p13000150 p13000200 p13000250 p13000300 p13000350 p13000400 '
                  'p13000450 p13000500 p11221 p11222 p11223',
    trade_payables='p11211',
    trade_payables_msme='p13100000 p13100001',
    trade_payables_other='p13100050 p13100051',
    st_lease='p13200000',
    c_other_financial_liab='p13200050 p13200100 p13200200 p13200250 p13200300 p13200350 p13200400 p11241 p11242 '
                           'p11243 p300010 p300006',
    other_current_liab='p13200150 p13200450 p10085 p13200591 p300014 p300015 p112341 p300016 p300017 p300018 '
                       'p300012 p300007 p300008 p300019 p11231 p11236 p11244 p13200501 p13200511 p11245 p11232 '
                       'p11233 p11234 p112342 p11235 p11237',
    st_provisions='p13300000 p13300001 p13300050 p13300051 p300013',
    ppe='p20000000 p1011 p1012 p1013 p1014 p1015 p1016 p1017 p20000101 p20000151 p20000251',
    goodwill='p20001001',
    intangibles='p20001000 p20001051 p20001101 p20001151 p20001200 p20001251',
    cwip='p20002000 p20002001',
    intangible_dev='p20003000 p20003001',
    investment_property='p20100000',
    nc_investments='p20100050 p20100100 p20100150 p20100200 p20100250 p20100300 p20100350',
    deferred_tax_assets='p20200000',
    capital_advances='p20300000',
    nc_loans='p20300050 p20300100',
    nc_trade_receivables='p20400000',
    nc_other_financial='p20400050',
    other_nc_assets='p20400100 p1018',
    c_investments='p21000000 p21000050 p21000100 p21000150 p21000200 p21000250 p21000300',
    inventories='p21100000 p21100050 p21100100 p21100101 p21100150 p10031 p21100200 p21100250 p21100300',
    trade_receivables='p21200000 p10040 p10041',
    cash='p21300000 p21300001 p21300050 p21300051 p21300100 p21300101 p21300150 p21500131 '
         'account_journal_payment_debit_account_id account_journal_payment_credit_account_id transfer_account_id',
    c_loans='p21400000',
    c_other_financial='p10061',
    c_advances='p21400050 p10071 p100595 p21500001 p21500011 p10051 p10052 p10053 p100531 p10054 p10055 p10056 '
               'p10057 p21500121 p10084 p21500141',
    current_tax_assets='p10058 p21500091',
    other_current_assets='p21500000',
    # statement of profit and loss
    revenue='p20011 p20012 p20013 p20021 p20022 p30002000',
    interest_income='p31000000 p2010',
    dividend_income='p31001000',
    other_income='p2011 p2013 2012 p213202 default_cash_difference_income_account_id',
    materials='p40000000 p211230 p40000001 p40000002 p40000003 p40000004 p40000005 p40000006',
    purchases_stock='p40000050 p2115 p2107 p2122 p40000051',
    inventory_change='p2121 p2123 p40000100 p40000101 p40000150 p40000151 p40000200 p40000201',
    employee='p40000250 p300001 p300002 p300003 p300004 p300005 p300011 p300022 p2101 p2114 p21181 p40000251 '
             'p40000252 p40000254 p40000255',
    finance='p40000300 p2117 p40000301 p40000302 p40000303',
    depreciation='p40000350 p40000351 p213300',
    other_expenses='p40000400 p211240 p211220 p2113 p2110 p211250 p300023 p2108 p2100 p2111 p2103 p2105 p300021 '
                   'p2131 p2109 p2102 p300020 p2104 p211210 p2112 p2116 p213201 p21182 p21183 p2106 p2132 '
                   'p40000401 p40000402 p40000403 p40000404 p40000405 p40000406 p40000407 p40000408 p40000409 '
                   'p40000410 p40000411 p40000412 default_cash_difference_expense_account_id',
)
# the accounts that change side with their balance
TEMPLATE_RULES.update({
    'p300009': ('c_advances', 'other_current_liab'),  # advance to employee
    'p10059': ('other_current_assets', 'other_current_liab'),  # tax current account - receivable
    'p11239': ('other_current_assets', 'other_current_liab'),  # tax current account - payable
    'account_journal_suspense_account_id': ('other_current_assets', 'other_current_liab'),
})

# the Schedule III tags of l10n_in (xml id after 'l10n_in.account_tag_')
TAG_RULES = {
    'share_capital': 'share_capital',
    'reserves_surplus': 'other_equity',
    'money_received_against_share_warrants': 'share_warrants',
    'share_application_money_pending_allotment': 'share_application',
    'long_term_borrowings': 'lt_borrowings',
    'deferred_tax_liabilities': 'deferred_tax_liab',
    'other_long_term_liabilities': 'other_nc_liab',
    'long_term_provisions': 'lt_provisions',
    'short_term_borrowings': 'st_borrowings',
    'trade_payables': 'trade_payables',
    'other_current_liabilities': 'other_current_liab',
    'short_term_provisions': 'st_provisions',
    'property_plant_equipment': 'ppe',
    'non_current_investments': 'nc_investments',
    'deferred_tax_assets': 'deferred_tax_assets',
    'long_term_loans_and_advances': 'nc_loans',
    'other_non_current_assets': 'other_nc_assets',
    'current_investments': 'c_investments',
    'inventories': 'inventories',
    'trade_receivables': 'trade_receivables',
    'cash_and_cash_equivalents': 'cash',
    'short_term_loans_and_advances': 'c_advances',
    'other_current_assets': 'other_current_assets',
    'sale_of_products': 'revenue',
    'sale_of_services': 'revenue',
    'other_operating_revenues': 'revenue',
    'interest_income': 'interest_income',
    'dividend_income': 'dividend_income',
    'net_gain_loss': 'other_income',
    'other_non_operating_income': 'other_income',
    'closing_stock': 'inventory_change',
}

# by the type of the account: (rule, known). An account placed only by a type that does not say enough
# (known False) is listed as unmapped: it still lands on the line of its type, so the statements balance.
TYPE_RULES = {
    'asset_receivable': ('trade_receivables', True),
    'asset_cash': ('cash', True),
    'asset_current': (('other_current_assets', 'other_current_liab'), False),
    'asset_non_current': ('other_nc_assets', False),
    'asset_prepayments': ('c_advances', True),
    'asset_fixed': ('ppe', False),
    'liability_payable': ('trade_payables', True),
    'liability_credit_card': ('st_borrowings', True),
    'liability_current': (('other_current_assets', 'other_current_liab'), False),
    'liability_non_current': ('other_nc_liab', False),
    'equity': ('other_equity', False),
    'equity_unaffected': ('other_equity', True),
    'equity_retained': ('other_equity', True),
    'income': ('revenue', False),
    'income_other': ('other_income', False),
    'expense': ('other_expenses', False),
    'expense_other': ('other_expenses', False),
    'expense_depreciation': ('depreciation', True),
    'expense_direct_cost': ('purchases_stock', False),
}
# receivables and payables that are not trade (non_trade on the account)
NON_TRADE_RULE = ('other_current_assets', 'other_current_liab')


# ---------------------------------------------------------------------------------------------------------------
# Lines of the statements. Rows: (kind, key, label, level, extra)
#   'title': a heading; 'line': extra = the categories it adds up (after the split of the trade payables);
#   'total': extra = the lines it adds up; 'placeholder': a line printed without amounts.
# ---------------------------------------------------------------------------------------------------------------

LABELS = {
    # balance sheet, Division I
    'd1_el': _lt("I. EQUITY AND LIABILITIES"),
    'd1_shareholders': _lt("(1) Shareholders' funds"),
    'd1_share_capital': _lt("(a) Share capital"),
    'd1_reserves': _lt("(b) Reserves and surplus"),
    'd1_warrants': _lt("(c) Money received against share warrants"),
    'd1_share_application': _lt("(2) Share application money pending allotment"),
    'd1_ncl': _lt("(3) Non-current liabilities"),
    'd1_lt_borrowings': _lt("(a) Long-term borrowings"),
    'd1_dtl': _lt("(b) Deferred tax liabilities (Net)"),
    'd1_other_lt_liab': _lt("(c) Other long-term liabilities"),
    'd1_lt_provisions': _lt("(d) Long-term provisions"),
    'd1_cl': _lt("(4) Current liabilities"),
    'd1_st_borrowings': _lt("(a) Short-term borrowings"),
    'd1_tp': _lt("(b) Trade payables"),
    'tp_msme': _lt("(A) total outstanding dues of micro enterprises and small enterprises"),
    'tp_other': _lt("(B) total outstanding dues of creditors other than micro enterprises and small enterprises"),
    'd1_other_cl': _lt("(c) Other current liabilities"),
    'd1_st_provisions': _lt("(d) Short-term provisions"),
    'total_liabilities': _lt("TOTAL"),
    'd1_assets': _lt("II. ASSETS"),
    'd1_nca': _lt("(1) Non-current assets"),
    'd1_ppe_head': _lt("(a) Property, Plant and Equipment and Intangible assets"),
    'd1_ppe': _lt("(i) Property, Plant and Equipment"),
    'd1_intangibles': _lt("(ii) Intangible assets"),
    'd1_cwip': _lt("(iii) Capital work-in-progress"),
    'd1_intangible_dev': _lt("(iv) Intangible assets under development"),
    'd1_nc_investments': _lt("(b) Non-current investments"),
    'd1_dta': _lt("(c) Deferred tax assets (net)"),
    'd1_lt_loans': _lt("(d) Long-term loans and advances"),
    'd1_other_nca': _lt("(e) Other non-current assets"),
    'd1_ca': _lt("(2) Current assets"),
    'd1_c_investments': _lt("(a) Current investments"),
    'd1_inventories': _lt("(b) Inventories"),
    'd1_trade_receivables': _lt("(c) Trade receivables"),
    'd1_cash': _lt("(d) Cash and cash equivalents"),
    'd1_st_loans': _lt("(e) Short-term loans and advances"),
    'd1_other_ca': _lt("(f) Other current assets"),
    'total_assets': _lt("TOTAL"),
    # balance sheet, Division II
    'd2_assets': _lt("ASSETS"),
    'd2_nca': _lt("(1) Non-current assets"),
    'd2_ppe': _lt("(a) Property, Plant and Equipment"),
    'd2_cwip': _lt("(b) Capital work-in-progress"),
    'd2_investment_property': _lt("(c) Investment Property"),
    'd2_goodwill': _lt("(d) Goodwill"),
    'd2_intangibles': _lt("(e) Other Intangible assets"),
    'd2_intangible_dev': _lt("(f) Intangible assets under development"),
    'd2_biological': _lt("(g) Biological Assets other than bearer plants"),
    'd2_nc_fin': _lt("(h) Financial Assets"),
    'd2_nc_investments': _lt("(i) Investments"),
    'd2_nc_receivables': _lt("(ii) Trade receivables"),
    'd2_nc_loans': _lt("(iii) Loans"),
    'd2_nc_other_fin': _lt("(iv) Others"),
    'd2_dta': _lt("(i) Deferred tax assets (net)"),
    'd2_other_nca': _lt("(j) Other non-current assets"),
    'd2_ca': _lt("(2) Current assets"),
    'd2_inventories': _lt("(a) Inventories"),
    'd2_c_fin': _lt("(b) Financial Assets"),
    'd2_c_investments': _lt("(i) Investments"),
    'd2_trade_receivables': _lt("(ii) Trade receivables"),
    'd2_cash': _lt("(iii) Cash and cash equivalents"),
    'd2_other_bank': _lt("(iv) Bank balances other than (iii) above"),
    'd2_c_loans': _lt("(v) Loans"),
    'd2_c_other_fin': _lt("(vi) Others"),
    'd2_cta': _lt("(c) Current Tax Assets (Net)"),
    'd2_other_ca': _lt("(d) Other current assets"),
    'd2_total_assets': _lt("Total Assets"),
    'd2_el': _lt("EQUITY AND LIABILITIES"),
    'd2_equity': _lt("Equity"),
    'd2_share_capital': _lt("(a) Equity Share capital"),
    'd2_other_equity': _lt("(b) Other Equity"),
    'd2_liabilities': _lt("LIABILITIES"),
    'd2_ncl': _lt("(1) Non-current liabilities"),
    'd2_ncl_fin': _lt("(a) Financial Liabilities"),
    'd2_lt_borrowings': _lt("(i) Borrowings"),
    'd2_lt_lease': _lt("(ia) Lease liabilities"),
    'd2_nc_tp': _lt("(ii) Trade Payables"),
    'nc_tp_msme': _lt("(A) total outstanding dues of micro enterprises and small enterprises"),
    'nc_tp_other': _lt("(B) total outstanding dues of creditors other than micro enterprises and small enterprises"),
    'd2_nc_other_fin_liab': _lt("(iii) Other financial liabilities"),
    'd2_lt_provisions': _lt("(b) Provisions"),
    'd2_dtl': _lt("(c) Deferred tax liabilities (Net)"),
    'd2_other_ncl': _lt("(d) Other non-current liabilities"),
    'd2_cl': _lt("(2) Current liabilities"),
    'd2_cl_fin': _lt("(a) Financial Liabilities"),
    'd2_st_borrowings': _lt("(i) Borrowings"),
    'd2_st_lease': _lt("(ia) Lease liabilities"),
    'd2_tp': _lt("(ii) Trade Payables"),
    'd2_c_other_fin_liab': _lt("(iii) Other financial liabilities"),
    'd2_other_cl': _lt("(b) Other current liabilities"),
    'd2_st_provisions': _lt("(c) Provisions"),
    'd2_ctl': _lt("(d) Current Tax Liabilities (Net)"),
    'd2_total_liabilities': _lt("Total Equity and Liabilities"),
    # statement of profit and loss
    'revenue': _lt("I. Revenue from operations"),
    'other_income': _lt("II. Other income"),
    'total_income': _lt("III. Total Income (I + II)"),
    'expenses': _lt("IV. Expenses:"),
    'materials': _lt("Cost of materials consumed"),
    'purchases_stock': _lt("Purchases of Stock-in-Trade"),
    'd1_inventory_change': _lt("Changes in inventories of finished goods, work-in-progress and Stock-in-Trade"),
    'd2_inventory_change': _lt("Changes in inventories of finished goods, Stock-in-Trade and work-in-progress"),
    'employee': _lt("Employee benefits expense"),
    'finance': _lt("Finance costs"),
    'depreciation': _lt("Depreciation and amortization expense"),
    'other_expenses': _lt("Other expenses"),
    'total_expenses': _lt("Total expenses (IV)"),
    'd1_pbt_exc': _lt("V. Profit before exceptional and extraordinary items and tax (III - IV)"),
    'd1_exceptional': _lt("VI. Exceptional items"),
    'd1_pb_extra': _lt("VII. Profit before extraordinary items and tax (V - VI)"),
    'd1_extraordinary': _lt("VIII. Extraordinary Items"),
    'd1_pbt': _lt("IX. Profit before tax (VII - VIII)"),
    'd1_tax': _lt("X. Tax expense:"),
    'current_tax': _lt("(1) Current tax"),
    'deferred_tax': _lt("(2) Deferred tax"),
    'd1_profit_continuing': _lt("XI. Profit (Loss) for the period from continuing operations (IX - X)"),
    'd1_disc_profit': _lt("XII. Profit/(loss) from discontinuing operations"),
    'd1_disc_tax': _lt("XIII. Tax expense of discontinuing operations"),
    'd1_disc_net': _lt("XIV. Profit/(loss) from Discontinuing operations (after tax) (XII - XIII)"),
    'd1_profit': _lt("XV. Profit (Loss) for the period (XI + XIV)"),
    'd1_eps': _lt("XVI. Earnings per equity share:"),
    'eps_basic': _lt("(1) Basic"),
    'eps_diluted': _lt("(2) Diluted"),
    'd2_pbt_exc': _lt("V. Profit/(loss) before exceptional items and tax (III - IV)"),
    'd2_exceptional': _lt("VI. Exceptional Items"),
    'd2_pbt': _lt("VII. Profit/(loss) before tax (V - VI)"),
    'd2_tax': _lt("VIII. Tax expense:"),
    'd2_profit_continuing': _lt("IX. Profit (Loss) for the period from continuing operations (VII - VIII)"),
    'd2_disc_profit': _lt("X. Profit/(loss) from discontinued operations"),
    'd2_disc_tax': _lt("XI. Tax expense of discontinued operations"),
    'd2_disc_net': _lt("XII. Profit/(loss) from Discontinued operations (after tax) (X - XI)"),
    'd2_profit': _lt("XIII. Profit/(loss) for the period (IX + XII)"),
    'd2_oci': _lt("XIV. Other Comprehensive Income"),
    'oci_items': _lt("A. Items that will not be reclassified to profit or loss"),
    'oci_reclass': _lt("B. Items that will be reclassified to profit or loss"),
    'd2_tci': _lt("XV. Total Comprehensive Income for the period (XIII + XIV)"),
    'd2_eps': _lt("XVI. Earnings per equity share (for continuing operations):"),
    # cash flow statement
    'cf_operating': _lt("A. Cash flow from operating activities"),
    'cf_pbt': _lt("Profit before tax"),
    'cf_adjustments': _lt("Adjustments for:"),
    'cf_depreciation': _lt("Depreciation and amortisation expense"),
    'cf_finance': _lt("Finance costs"),
    'cf_interest_income': _lt("Interest income"),
    'cf_dividend_income': _lt("Dividend income"),
    'cf_oci': _lt("Other comprehensive income"),
    'cf_before_wc': _lt("Operating profit before working capital changes"),
    'cf_wc': _lt("Changes in working capital:"),
    'cf_receivables': _lt("(Increase)/decrease in trade receivables"),
    'cf_inventories': _lt("(Increase)/decrease in inventories"),
    'cf_other_assets': _lt("(Increase)/decrease in loans, advances and other assets"),
    'cf_payables': _lt("Increase/(decrease) in trade payables"),
    'cf_other_liab': _lt("Increase/(decrease) in other liabilities"),
    'cf_provisions': _lt("Increase/(decrease) in provisions"),
    'cf_generated': _lt("Cash generated from operations"),
    'cf_taxes': _lt("Income taxes paid (net of refunds)"),
    'cf_net_operating': _lt("Net cash from operating activities (A)"),
    'cf_investing': _lt("B. Cash flow from investing activities"),
    'cf_capex': _lt("Purchase of property, plant and equipment and intangible assets (net of disposals)"),
    'cf_investments': _lt("Purchase and sale of investments (net)"),
    'cf_loans': _lt("Loans given and bank deposits (net)"),
    'cf_interest_received': _lt("Interest received"),
    'cf_dividends_received': _lt("Dividends received"),
    'cf_net_investing': _lt("Net cash from investing activities (B)"),
    'cf_financing': _lt("C. Cash flow from financing activities"),
    'cf_share_capital': _lt("Proceeds from issue of share capital"),
    'cf_borrowings': _lt("Proceeds from / (repayment of) borrowings (net)"),
    'cf_lease': _lt("Payment of lease liabilities"),
    'cf_finance_paid': _lt("Finance costs paid"),
    'cf_other_equity': _lt("Dividends paid and other movements in equity"),
    'cf_net_financing': _lt("Net cash from financing activities (C)"),
    'cf_net_change': _lt("Net increase / (decrease) in cash and cash equivalents (A + B + C)"),
    'cf_cash_start': _lt("Cash and cash equivalents at the beginning of the period"),
    'cf_cash_end': _lt("Cash and cash equivalents at the end of the period"),
}


def _labelled(rows):
    """The rows with their label, by their key (a key 'd1_...' or 'd2_...' may be printed under another key)."""
    return [(row[0], row[1], LABELS[row[2] or row[1]]) + tuple(row[3:]) for row in rows]


def _lines(rows):
    return tuple(row[1] for row in rows if row[0] == 'line')


_D1_EQUITY_LIABILITIES = [
    ('title', 'd1_el', None, 0, None),
    ('title', 'd1_shareholders', None, 1, None),
    ('line', 'share_capital', 'd1_share_capital', 2, ('share_capital',)),
    ('line', 'reserves', 'd1_reserves', 2, ('other_equity',)),
    ('line', 'warrants', 'd1_warrants', 2, ('share_warrants',)),
    ('line', 'share_application', 'd1_share_application', 1, ('share_application',)),
    ('title', 'd1_ncl', None, 1, None),
    ('line', 'lt_borrowings', 'd1_lt_borrowings', 2, ('lt_borrowings', 'lt_lease')),
    ('line', 'dtl', 'd1_dtl', 2, ('deferred_tax_liab',)),
    ('line', 'other_lt_liab', 'd1_other_lt_liab', 2,
     ('nc_tp_msme', 'nc_tp_other', 'nc_other_financial_liab', 'other_nc_liab')),
    ('line', 'lt_provisions', 'd1_lt_provisions', 2, ('lt_provisions',)),
    ('title', 'd1_cl', None, 1, None),
    ('line', 'st_borrowings', 'd1_st_borrowings', 2, ('st_borrowings',)),
    ('title', 'd1_tp', None, 2, None),
    ('line', 'tp_msme', None, 3, ('tp_msme',)),
    ('line', 'tp_other', None, 3, ('tp_other',)),
    ('line', 'other_cl', 'd1_other_cl', 2, ('st_lease', 'c_other_financial_liab', 'other_current_liab')),
    ('line', 'st_provisions', 'd1_st_provisions', 2, ('st_provisions', 'current_tax_liab')),
]
_D1_ASSETS = [
    ('title', 'd1_assets', None, 0, None),
    ('title', 'd1_nca', None, 1, None),
    ('title', 'd1_ppe_head', None, 2, None),
    ('line', 'ppe', 'd1_ppe', 3, ('ppe', 'biological')),
    ('line', 'intangibles', 'd1_intangibles', 3, ('intangibles', 'goodwill')),
    ('line', 'cwip', 'd1_cwip', 3, ('cwip',)),
    ('line', 'intangible_dev', 'd1_intangible_dev', 3, ('intangible_dev',)),
    ('line', 'nc_investments', 'd1_nc_investments', 2, ('nc_investments', 'investment_property')),
    ('line', 'dta', 'd1_dta', 2, ('deferred_tax_assets',)),
    ('line', 'lt_loans', 'd1_lt_loans', 2, ('nc_loans', 'nc_other_financial', 'capital_advances')),
    ('line', 'other_nca', 'd1_other_nca', 2, ('nc_trade_receivables', 'other_nc_assets')),
    ('title', 'd1_ca', None, 1, None),
    ('line', 'c_investments', 'd1_c_investments', 2, ('c_investments',)),
    ('line', 'inventories', 'd1_inventories', 2, ('inventories',)),
    ('line', 'trade_receivables', 'd1_trade_receivables', 2, ('trade_receivables',)),
    ('line', 'cash', 'd1_cash', 2, ('cash', 'other_bank_balances')),
    ('line', 'st_loans', 'd1_st_loans', 2, ('c_loans', 'c_other_financial', 'c_advances', 'current_tax_assets')),
    ('line', 'other_ca', 'd1_other_ca', 2, ('other_current_assets',)),
]
BALANCE_SHEET_D1 = _labelled(
    _D1_EQUITY_LIABILITIES + [('total', 'total_liabilities', None, 0, _lines(_D1_EQUITY_LIABILITIES))]
    + _D1_ASSETS + [('total', 'total_assets', None, 0, _lines(_D1_ASSETS))])

_D2_ASSETS = [
    ('title', 'd2_assets', None, 0, None),
    ('title', 'd2_nca', None, 1, None),
    ('line', 'ppe', 'd2_ppe', 2, ('ppe',)),
    ('line', 'cwip', 'd2_cwip', 2, ('cwip',)),
    ('line', 'investment_property', 'd2_investment_property', 2, ('investment_property',)),
    ('line', 'goodwill', 'd2_goodwill', 2, ('goodwill',)),
    ('line', 'intangibles', 'd2_intangibles', 2, ('intangibles',)),
    ('line', 'intangible_dev', 'd2_intangible_dev', 2, ('intangible_dev',)),
    ('line', 'biological', 'd2_biological', 2, ('biological',)),
    ('title', 'd2_nc_fin', None, 2, None),
    ('line', 'nc_investments', 'd2_nc_investments', 3, ('nc_investments',)),
    ('line', 'nc_receivables', 'd2_nc_receivables', 3, ('nc_trade_receivables',)),
    ('line', 'nc_loans', 'd2_nc_loans', 3, ('nc_loans',)),
    ('line', 'nc_other_fin', 'd2_nc_other_fin', 3, ('nc_other_financial',)),
    ('line', 'dta', 'd2_dta', 2, ('deferred_tax_assets',)),
    ('line', 'other_nca', 'd2_other_nca', 2, ('capital_advances', 'other_nc_assets')),
    ('title', 'd2_ca', None, 1, None),
    ('line', 'inventories', 'd2_inventories', 2, ('inventories',)),
    ('title', 'd2_c_fin', None, 2, None),
    ('line', 'c_investments', 'd2_c_investments', 3, ('c_investments',)),
    ('line', 'trade_receivables', 'd2_trade_receivables', 3, ('trade_receivables',)),
    ('line', 'cash', 'd2_cash', 3, ('cash',)),
    ('line', 'other_bank', 'd2_other_bank', 3, ('other_bank_balances',)),
    ('line', 'c_loans', 'd2_c_loans', 3, ('c_loans',)),
    ('line', 'c_other_fin', 'd2_c_other_fin', 3, ('c_other_financial',)),
    ('line', 'cta', 'd2_cta', 2, ('current_tax_assets',)),
    ('line', 'other_ca', 'd2_other_ca', 2, ('c_advances', 'other_current_assets')),
]
_D2_EQUITY_LIABILITIES = [
    ('title', 'd2_el', None, 0, None),
    ('title', 'd2_equity', None, 1, None),
    ('line', 'share_capital', 'd2_share_capital', 2, ('share_capital',)),
    ('line', 'other_equity', 'd2_other_equity', 2, ('other_equity', 'share_warrants', 'share_application')),
    ('title', 'd2_liabilities', None, 1, None),
    ('title', 'd2_ncl', None, 1, None),
    ('title', 'd2_ncl_fin', None, 2, None),
    ('line', 'lt_borrowings', 'd2_lt_borrowings', 3, ('lt_borrowings',)),
    ('line', 'lt_lease', 'd2_lt_lease', 3, ('lt_lease',)),
    ('title', 'd2_nc_tp', None, 3, None),
    ('line', 'nc_tp_msme', None, 4, ('nc_tp_msme',)),
    ('line', 'nc_tp_other', None, 4, ('nc_tp_other',)),
    ('line', 'nc_other_fin_liab', 'd2_nc_other_fin_liab', 3, ('nc_other_financial_liab',)),
    ('line', 'lt_provisions', 'd2_lt_provisions', 2, ('lt_provisions',)),
    ('line', 'dtl', 'd2_dtl', 2, ('deferred_tax_liab',)),
    ('line', 'other_ncl', 'd2_other_ncl', 2, ('other_nc_liab',)),
    ('title', 'd2_cl', None, 1, None),
    ('title', 'd2_cl_fin', None, 2, None),
    ('line', 'st_borrowings', 'd2_st_borrowings', 3, ('st_borrowings',)),
    ('line', 'st_lease', 'd2_st_lease', 3, ('st_lease',)),
    ('title', 'd2_tp', None, 3, None),
    ('line', 'tp_msme', None, 4, ('tp_msme',)),
    ('line', 'tp_other', None, 4, ('tp_other',)),
    ('line', 'c_other_fin_liab', 'd2_c_other_fin_liab', 3, ('c_other_financial_liab',)),
    ('line', 'other_cl', 'd2_other_cl', 2, ('other_current_liab',)),
    ('line', 'st_provisions', 'd2_st_provisions', 2, ('st_provisions',)),
    ('line', 'ctl', 'd2_ctl', 2, ('current_tax_liab',)),
]
BALANCE_SHEET_D2 = _labelled(
    _D2_ASSETS + [('total', 'total_assets', 'd2_total_assets', 0, _lines(_D2_ASSETS))]
    + _D2_EQUITY_LIABILITIES
    + [('total', 'total_liabilities', 'd2_total_liabilities', 0, _lines(_D2_EQUITY_LIABILITIES))])

BALANCE_SHEETS = {'div1': BALANCE_SHEET_D1, 'div2': BALANCE_SHEET_D2}

# the categories behind each line of a balance sheet, and which lines are assets
BALANCE_SHEET_ASSET_LINES = {
    division: {row[1] for row in rows if row[0] == 'line' and set(row[4]) <= set(ASSET_CATEGORIES)}
    for division, rows in BALANCE_SHEETS.items()
}

# Statement of profit and loss. 'line': extra = (categories, sign): 1 for income (a credit printed positive),
# -1 for an expense; 'total': extra = [(sign, line or total)].
_PL_EXPENSES = [
    ('line', 'materials', None, 1, (('materials',), -1)),
    ('line', 'purchases_stock', None, 1, (('purchases_stock',), -1)),
    ('line', 'inventory_change', None, 1, (('inventory_change',), -1)),
    ('line', 'employee', None, 1, (('employee',), -1)),
    ('line', 'finance', None, 1, (('finance',), -1)),
    ('line', 'depreciation', None, 1, (('depreciation',), -1)),
]
_EXPENSE_LINES = [(1, 'materials'), (1, 'purchases_stock'), (1, 'inventory_change'), (1, 'employee'),
                  (1, 'finance'), (1, 'depreciation'), (1, 'other_expenses')]

PROFIT_LOSS_D1 = _labelled([
    ('line', 'revenue', None, 0, (('revenue',), 1)),
    ('line', 'other_income', None, 0, (('other_income', 'interest_income', 'dividend_income'), 1)),
    ('total', 'total_income', None, 0, [(1, 'revenue'), (1, 'other_income')]),
    ('title', 'expenses', None, 0, None),
    *[row if row[1] != 'inventory_change' else row[:2] + ('d1_inventory_change',) + row[3:] for row in _PL_EXPENSES],
    ('line', 'other_expenses', None, 1, (('other_expenses', 'oci_items', 'oci_reclass'), -1)),
    ('total', 'total_expenses', None, 0, _EXPENSE_LINES),
    ('total', 'pbt_exc', 'd1_pbt_exc', 0, [(1, 'total_income'), (-1, 'total_expenses')]),
    ('line', 'exceptional', 'd1_exceptional', 0, (('exceptional',), -1)),
    ('total', 'pb_extra', 'd1_pb_extra', 0, [(1, 'pbt_exc'), (-1, 'exceptional')]),
    ('line', 'extraordinary', 'd1_extraordinary', 0, (('extraordinary',), -1)),
    ('total', 'pbt', 'd1_pbt', 0, [(1, 'pb_extra'), (-1, 'extraordinary')]),
    ('title', 'tax', 'd1_tax', 0, None),
    ('line', 'current_tax', None, 1, (('current_tax',), -1)),
    ('line', 'deferred_tax', None, 1, (('deferred_tax',), -1)),
    ('total', 'profit_continuing', 'd1_profit_continuing', 0,
     [(1, 'pbt'), (-1, 'current_tax'), (-1, 'deferred_tax')]),
    ('line', 'disc_profit', 'd1_disc_profit', 0, ((), 1)),
    ('line', 'disc_tax', 'd1_disc_tax', 0, ((), -1)),
    ('total', 'disc_net', 'd1_disc_net', 0, [(1, 'disc_profit'), (-1, 'disc_tax')]),
    ('total', 'profit', 'd1_profit', 0, [(1, 'profit_continuing'), (1, 'disc_net')]),
    ('title', 'eps', 'd1_eps', 0, None),
    ('placeholder', 'eps_basic', None, 1, None),
    ('placeholder', 'eps_diluted', None, 1, None),
])

PROFIT_LOSS_D2 = _labelled([
    ('line', 'revenue', None, 0, (('revenue',), 1)),
    ('line', 'other_income', None, 0, (('other_income', 'interest_income', 'dividend_income'), 1)),
    ('total', 'total_income', None, 0, [(1, 'revenue'), (1, 'other_income')]),
    ('title', 'expenses', None, 0, None),
    *[row if row[1] != 'inventory_change' else row[:2] + ('d2_inventory_change',) + row[3:] for row in _PL_EXPENSES],
    ('line', 'other_expenses', None, 1, (('other_expenses',), -1)),
    ('total', 'total_expenses', None, 0, _EXPENSE_LINES),
    ('total', 'pbt_exc', 'd2_pbt_exc', 0, [(1, 'total_income'), (-1, 'total_expenses')]),
    ('line', 'exceptional', 'd2_exceptional', 0, (('exceptional', 'extraordinary'), -1)),
    ('total', 'pbt', 'd2_pbt', 0, [(1, 'pbt_exc'), (-1, 'exceptional')]),
    ('title', 'tax', 'd2_tax', 0, None),
    ('line', 'current_tax', None, 1, (('current_tax',), -1)),
    ('line', 'deferred_tax', None, 1, (('deferred_tax',), -1)),
    ('total', 'profit_continuing', 'd2_profit_continuing', 0,
     [(1, 'pbt'), (-1, 'current_tax'), (-1, 'deferred_tax')]),
    ('line', 'disc_profit', 'd2_disc_profit', 0, ((), 1)),
    ('line', 'disc_tax', 'd2_disc_tax', 0, ((), -1)),
    ('total', 'disc_net', 'd2_disc_net', 0, [(1, 'disc_profit'), (-1, 'disc_tax')]),
    ('total', 'profit', 'd2_profit', 0, [(1, 'profit_continuing'), (1, 'disc_net')]),
    ('title', 'oci', 'd2_oci', 0, None),
    ('line', 'oci_items', None, 1, (('oci_items',), 1)),
    ('line', 'oci_reclass', None, 1, (('oci_reclass',), 1)),
    ('total', 'tci', 'd2_tci', 0, [(1, 'profit'), (1, 'oci_items'), (1, 'oci_reclass')]),
    ('title', 'eps', 'd2_eps', 0, None),
    ('placeholder', 'eps_basic', None, 1, None),
    ('placeholder', 'eps_diluted', None, 1, None),
])

PROFIT_LOSS = {'div1': PROFIT_LOSS_D1, 'div2': PROFIT_LOSS_D2}
# the line of the statement whose amount is the result carried to the balance sheet
PROFIT_LOSS_RESULT = {'div1': 'profit', 'div2': 'tci'}

# Cash flow statement, indirect method. 'line': extra = (kind, categories): kind 'pl' (the balance of the
# income or expense categories in the period, with the sign of a cash inflow), 'bs' (the change of the
# balance sheet categories, as cash: an asset that grows uses cash, a liability that grows brings it), or a
# computed line; 'total': extra = [lines and totals].
_FIXED_ASSETS = ('ppe', 'cwip', 'goodwill', 'intangibles', 'intangible_dev', 'biological', 'capital_advances')
CASH_FLOW = _labelled([
    ('title', 'cf_operating', None, 0, None),
    ('line', 'cf_pbt', None, 1, ('pbt', ())),
    ('title', 'cf_adjustments', None, 1, None),
    ('line', 'cf_depreciation', None, 2, ('pl', ('depreciation',))),
    ('line', 'cf_finance', None, 2, ('pl', ('finance',))),
    ('line', 'cf_interest_income', None, 2, ('pl', ('interest_income',))),
    ('line', 'cf_dividend_income', None, 2, ('pl', ('dividend_income',))),
    ('line', 'cf_oci', None, 2, ('oci', ('oci_items', 'oci_reclass'))),
    ('total', 'cf_before_wc', None, 1, ['cf_pbt', 'cf_depreciation', 'cf_finance', 'cf_interest_income',
                                        'cf_dividend_income', 'cf_oci']),
    ('title', 'cf_wc', None, 1, None),
    ('line', 'cf_receivables', None, 2, ('bs', ('trade_receivables', 'nc_trade_receivables'))),
    ('line', 'cf_inventories', None, 2, ('bs', ('inventories',))),
    ('line', 'cf_other_assets', None, 2, ('bs', ('c_loans', 'c_other_financial', 'c_advances', 'other_current_assets',
                                                 'nc_other_financial', 'other_nc_assets'))),
    ('line', 'cf_payables', None, 2, ('bs', ('tp_msme', 'tp_other', 'nc_tp_msme', 'nc_tp_other'))),
    ('line', 'cf_other_liab', None, 2, ('bs', ('c_other_financial_liab', 'other_current_liab',
                                               'nc_other_financial_liab', 'other_nc_liab'))),
    ('line', 'cf_provisions', None, 2, ('bs', ('lt_provisions', 'st_provisions'))),
    ('total', 'cf_generated', None, 1, ['cf_before_wc', 'cf_receivables', 'cf_inventories', 'cf_other_assets',
                                        'cf_payables', 'cf_other_liab', 'cf_provisions']),
    ('line', 'cf_taxes', None, 1, ('taxes', ('current_tax', 'deferred_tax', 'current_tax_liab', 'current_tax_assets',
                                             'deferred_tax_liab', 'deferred_tax_assets'))),
    ('total', 'cf_net_operating', None, 0, ['cf_generated', 'cf_taxes']),
    ('title', 'cf_investing', None, 0, None),
    ('line', 'cf_capex', None, 1, ('capex', _FIXED_ASSETS + ('depreciation',))),
    ('line', 'cf_investments', None, 1, ('bs', ('nc_investments', 'c_investments', 'investment_property'))),
    ('line', 'cf_loans', None, 1, ('bs', ('nc_loans', 'other_bank_balances'))),
    ('line', 'cf_interest_received', None, 1, ('received', ('interest_income',))),
    ('line', 'cf_dividends_received', None, 1, ('received', ('dividend_income',))),
    ('total', 'cf_net_investing', None, 0, ['cf_capex', 'cf_investments', 'cf_loans', 'cf_interest_received',
                                            'cf_dividends_received']),
    ('title', 'cf_financing', None, 0, None),
    ('line', 'cf_share_capital', None, 1, ('bs', ('share_capital', 'share_warrants', 'share_application'))),
    ('line', 'cf_borrowings', None, 1, ('bs', ('lt_borrowings', 'st_borrowings'))),
    ('line', 'cf_lease', None, 1, ('bs', ('lt_lease', 'st_lease'))),
    ('line', 'cf_finance_paid', None, 1, ('received', ('finance',))),
    ('line', 'cf_other_equity', None, 1, ('bs', ('other_equity',))),
    ('total', 'cf_net_financing', None, 0, ['cf_share_capital', 'cf_borrowings', 'cf_lease', 'cf_finance_paid',
                                            'cf_other_equity']),
    ('total', 'cf_net_change', None, 0, ['cf_net_operating', 'cf_net_investing', 'cf_net_financing']),
    ('line', 'cf_cash_start', None, 0, ('cash_start', ('cash',))),
    ('total', 'cf_cash_end', None, 0, ['cf_net_change', 'cf_cash_start']),
])


# the categories of the face of the balance sheet that are not mapping choices: the split trade payables
SPLIT_LABELS = {
    'tp_msme': 'trade_payables_msme', 'tp_other': 'trade_payables_other',
    'nc_tp_msme': 'nc_trade_payables_msme', 'nc_tp_other': 'nc_trade_payables_other',
}


def category_side(rule, balance):
    """The category of a balance (debit - credit) under ``rule``: a category, or (debit, credit) categories;
    a category that changes side with its balance (SIDES) moves to its other side."""
    if isinstance(rule, tuple):
        return rule[0] if balance >= 0 else rule[1]
    if rule in SIDES:
        return SIDES[rule][0] if balance >= 0 else SIDES[rule][1]
    return rule


def line_category(category, msme):
    """The category of a balance sheet line: the trade payables split by whether the vendor is a micro or small
    enterprise."""
    if category in TRADE_PAYABLES:
        return TRADE_PAYABLES[category][0 if msme else 1]
    return category
