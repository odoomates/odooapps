"""The IFRS financial statements (IAS 1, IAS 7) as data: the categories an account can be mapped to, where the
accounts go by their type, and the lines of the Statement of Financial Position, of the Statement of Profit or
Loss and Other Comprehensive Income (by nature or by function), of the Statement of Cash Flows (indirect method)
and of the Statement of Changes in Equity.

Nothing here reads the database: the reports give the balances, these tables say where they go.

A country module describes the accounts of its chart of accounts with a subclass of ``IfrsLayout`` (its
``CHARTS``, ``TEMPLATE_RULES``, ``FUNCTION_TEMPLATES``, ``CODE_RULES``) and registers it with
``om.ifrs.report._ifrs_layouts()``. It may change the labels, add categories and lines: the rows name their
labels by key, so a subclass that changes ``LABELS`` changes the printed lines.
"""
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)


def template_rules(prefix='', **groups):
    """{template id: category} of ``groups`` ({category: 'code code ...'}), each code prefixed by ``prefix``."""
    return {prefix + code: category for category, codes in groups.items() for code in codes.split()}


def lines_of(rows):
    """The keys of the 'line' rows of ``rows``."""
    return tuple(row[1] for row in rows if row[0] == 'line')


def with_operating(rows, operating):
    """``rows`` with the operating profit adding up ``operating``."""
    return [row if row[1] != 'operating_profit' else row[:4] + (operating,) for row in rows]


class IfrsLayout:
    """The generic IFRS layout: every account placed by its type, or by the mapping of the company.

    Rows of a statement: ``(kind, key, label key or None, level, extra[, sign])``

    - 'title': a heading;
    - 'line': ``extra`` = the categories it adds up (Statement of Cash Flows: see ``CASH_FLOW``); in the
      Statement of Profit or Loss an optional ``sign``: 1 (default) prints a credit positive, -1 a debit;
    - 'total': ``extra`` = the lines and totals it adds up, each a key or ``(sign, key)``.

    The label of a row is ``LABELS[label key or key]``.
    """
    # the key of the layout, and the chart templates (``res.company.chart_template``) and fiscal countries
    # (lower case codes) it is used for
    key = 'ifrs'
    CHARTS = ()
    COUNTRIES = ()

    # ------------------------------------------------------------------
    # Categories: what an account is, in IFRS terms. A category lands on one line of each statement.
    # ------------------------------------------------------------------
    CATEGORY_LABELS = {
        # non-current assets
        'ppe': _lt("Property, plant and equipment"),
        'rou_assets': _lt("Right-of-use assets"),
        'investment_property': _lt("Investment property"),
        'goodwill': _lt("Goodwill"),
        'intangibles': _lt("Intangible assets"),
        'equity_investments': _lt("Investments in associates and joint ventures"),
        'nc_financial': _lt("Other financial assets, non-current"),
        'deferred_tax_assets': _lt("Deferred tax assets"),
        'other_nc_assets': _lt("Other non-current assets"),
        # current assets
        'inventories': _lt("Inventories"),
        'trade_receivables': _lt("Trade receivables"),
        'other_receivables': _lt("Other receivables"),
        'prepayments': _lt("Prepayments and advances to suppliers"),
        'current_tax_assets': _lt("Current tax assets"),
        'c_financial': _lt("Other financial assets, current (deposits)"),
        'cash': _lt("Cash and cash equivalents"),
        # equity
        'share_capital': _lt("Share capital"),
        'statutory_reserve': _lt("Statutory reserve"),
        'other_reserves': _lt("Other reserves"),
        'retained_earnings': _lt("Retained earnings"),
        'dividends': _lt("Dividends"),
        # non-current liabilities
        'nc_borrowings': _lt("Borrowings, non-current"),
        'nc_lease': _lt("Lease liabilities, non-current"),
        'eosb': _lt("Employee benefit obligations"),
        'deferred_tax_liab': _lt("Deferred tax liabilities"),
        'nc_provisions': _lt("Provisions, non-current"),
        'other_nc_liab': _lt("Other non-current liabilities"),
        # current liabilities
        'trade_payables': _lt("Trade payables"),
        'other_payables': _lt("Other payables and accruals"),
        'contract_liabilities': _lt("Contract liabilities and advances from customers"),
        'c_borrowings': _lt("Borrowings, current (including bank overdrafts)"),
        'c_lease': _lt("Lease liabilities, current"),
        'current_tax_liab': _lt("Current tax liabilities"),
        'c_provisions': _lt("Provisions, current"),
        # profit or loss
        'revenue': _lt("Revenue"),
        'other_income': _lt("Other income"),
        'finance_income': _lt("Finance income"),
        'cost_of_sales': _lt("Cost of goods sold and materials used"),
        'employee': _lt("Employee benefits expense"),
        'depreciation': _lt("Depreciation and amortisation"),
        'impairment': _lt("Impairment losses on financial assets"),
        'other_expenses': _lt("Other operating expenses"),
        'finance_costs': _lt("Finance costs"),
        'share_associates': _lt("Share of profit of associates and joint ventures"),
        'income_tax': _lt("Income tax expense"),
        'oci_items': _lt("Other comprehensive income: not reclassified to profit or loss"),
        'oci_reclass': _lt("Other comprehensive income: may be reclassified to profit or loss"),
    }

    PL_CATEGORIES = ('revenue', 'other_income', 'finance_income', 'cost_of_sales', 'employee', 'depreciation',
                     'impairment', 'other_expenses', 'finance_costs', 'share_associates', 'income_tax', 'oci_items',
                     'oci_reclass')
    OCI_CATEGORIES = ('oci_items', 'oci_reclass')
    # the taxes on the profit: below the profit before tax, paid in the operating cash flows
    TAX_CATEGORIES = ('income_tax',)
    ASSET_CATEGORIES = ('ppe', 'rou_assets', 'investment_property', 'goodwill', 'intangibles', 'equity_investments',
                        'nc_financial', 'deferred_tax_assets', 'other_nc_assets', 'inventories', 'trade_receivables',
                        'other_receivables', 'prepayments', 'current_tax_assets', 'c_financial', 'cash')
    EQUITY_CATEGORIES = ('share_capital', 'statutory_reserve', 'other_reserves', 'retained_earnings', 'dividends')

    # the function of an expense (Statement of Profit or Loss by function, IAS 1.103)
    FUNCTION_LABELS = {
        'cost_of_sales': _lt("Cost of sales"),
        'distribution': _lt("Selling and distribution expenses"),
        'administrative': _lt("General and administrative expenses"),
        'other': _lt("Other expenses"),
    }
    # the categories split by function, and their function when the mapping does not say
    FUNCTION_DEFAULTS = {
        'cost_of_sales': 'cost_of_sales',
        'employee': 'administrative',
        'depreciation': 'administrative',
        'other_expenses': 'administrative',
    }

    # receivables and payables are read partner by partner: a customer in credit is an advance received, a vendor
    # in debit an advance paid
    TRADE_CATEGORIES = ('trade_receivables', 'trade_payables')

    # a category that changes side with its balance: (category of a debit balance, category of a credit balance)
    SIDES = {
        'cash': ('cash', 'c_borrowings'),
        'trade_receivables': ('trade_receivables', 'contract_liabilities'),
        'trade_payables': ('prepayments', 'trade_payables'),
        'other_receivables': ('other_receivables', 'other_payables'),
        'other_payables': ('other_receivables', 'other_payables'),
        'current_tax_assets': ('current_tax_assets', 'current_tax_liab'),
        'current_tax_liab': ('current_tax_assets', 'current_tax_liab'),
    }

    # ------------------------------------------------------------------
    # Where the accounts go: by the template id of the account (the part of its xml id after the company), then by
    # the template id of its parent accounts, then by the first digits of its code for a company on one of the
    # CHARTS, and last by its type. A rule is a category, or (category of a debit, category of a credit).
    # ------------------------------------------------------------------
    TEMPLATE_RULES = {
        # outstanding receipts and payments, the liquidity transfer account: money on its way to or from the bank
        'account_journal_payment_debit_account_id': 'cash',
        'account_journal_payment_credit_account_id': 'cash',
        'transfer_account_id': 'cash',
        # the bank suspense account: on the side of its balance
        'account_journal_suspense_account_id': ('other_receivables', 'other_payables'),
        'default_cash_difference_income_account_id': 'other_income',
        'default_cash_difference_expense_account_id': 'other_expenses',
    }
    # the function of the expenses of the chart that are not administrative: {template id: function}
    FUNCTION_TEMPLATES = {}
    # accounts added to a company on one of the CHARTS, by the first digits of their code (longest first)
    CODE_RULES = {}

    # by the type of the account: (rule, known). An account placed only by a type that does not say enough
    # (known False) is listed as unmapped: it still lands on the line of its type, so the statements balance. A
    # layout that knows its chart of accounts may mark more types as not enough (its chart rules place them).
    TYPE_RULES = {
        'asset_receivable': ('trade_receivables', True),
        'asset_cash': ('cash', True),
        'asset_current': (('other_receivables', 'other_payables'), False),
        'asset_non_current': ('other_nc_assets', False),
        'asset_prepayments': ('prepayments', True),
        'asset_fixed': ('ppe', True),
        'liability_payable': ('trade_payables', True),
        'liability_credit_card': ('c_borrowings', True),
        'liability_current': (('other_receivables', 'other_payables'), False),
        'liability_non_current': ('other_nc_liab', False),
        'equity': ('other_reserves', False),
        'equity_unaffected': ('retained_earnings', True),
        'equity_retained': ('retained_earnings', True),
        'income': ('revenue', True),
        'income_other': ('other_income', True),
        'expense': ('other_expenses', False),
        'expense_other': ('other_expenses', False),
        'expense_depreciation': ('depreciation', True),
        'expense_direct_cost': ('cost_of_sales', True),
    }
    # receivables and payables that are not trade (non_trade on the account), and the rule of an account whose
    # type fits no category of its statement
    NON_TRADE_RULE = ('other_receivables', 'other_payables')
    EARNINGS_FALLBACK = 'other_expenses'

    # where the income and expenses sit in the statement of financial position: the profit of the year and of the
    # earlier years in EARNINGS_CATEGORY, the other comprehensive income of all years in OCI_RESERVE (None: with
    # the profit, in EARNINGS_CATEGORY); the parts are labelled 'part_profit', 'part_brought_forward', 'part_oci'
    EARNINGS_CATEGORY = 'retained_earnings'
    OCI_RESERVE = 'other_reserves'

    # ------------------------------------------------------------------
    # The labels of the lines, by key (the .pot extractor misreads a translated label inside a tuple row)
    # ------------------------------------------------------------------
    LABELS = {
        # statement of financial position
        'assets': _lt("ASSETS"),
        'nca': _lt("Non-current assets"),
        'ppe': _lt("Property, plant and equipment"),
        'rou': _lt("Right-of-use assets"),
        'investment_property': _lt("Investment property"),
        'goodwill': _lt("Goodwill"),
        'intangibles': _lt("Intangible assets"),
        'equity_investments': _lt("Investments in associates and joint ventures"),
        'nc_financial': _lt("Other financial assets"),
        'dta': _lt("Deferred tax assets"),
        'other_nca': _lt("Other non-current assets"),
        'total_nca': _lt("Total non-current assets"),
        'ca': _lt("Current assets"),
        'inventories': _lt("Inventories"),
        'trade_receivables': _lt("Trade receivables"),
        'other_receivables': _lt("Other receivables"),
        'prepayments': _lt("Prepayments and advances"),
        'cta': _lt("Current tax assets"),
        'c_financial': _lt("Deposits and other financial assets"),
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
        'ncl': _lt("Non-current liabilities"),
        'nc_borrowings': _lt("Borrowings"),
        'nc_lease': _lt("Lease liabilities"),
        'eosb': _lt("Employee benefit obligations"),
        'dtl': _lt("Deferred tax liabilities"),
        'nc_provisions': _lt("Provisions"),
        'other_ncl': _lt("Other non-current liabilities"),
        'total_ncl': _lt("Total non-current liabilities"),
        'cl': _lt("Current liabilities"),
        'trade_payables': _lt("Trade payables"),
        'other_payables': _lt("Other payables and accruals"),
        'contract_liabilities': _lt("Contract liabilities"),
        'c_borrowings': _lt("Borrowings"),
        'c_lease': _lt("Lease liabilities"),
        'ctl': _lt("Current tax liabilities"),
        'c_provisions': _lt("Provisions"),
        'total_cl': _lt("Total current liabilities"),
        'total_liabilities': _lt("Total liabilities"),
        'total_el': _lt("TOTAL EQUITY AND LIABILITIES"),
        # statement of profit or loss and other comprehensive income
        'revenue': _lt("Revenue"),
        'other_income': _lt("Other income"),
        'cost_of_sales': _lt("Cost of goods sold and materials used"),
        'employee': _lt("Employee benefits expense"),
        'depreciation': _lt("Depreciation and amortisation"),
        'impairment': _lt("Impairment losses on financial assets"),
        'other_expenses': _lt("Other operating expenses"),
        'fn_cost_of_sales': _lt("Cost of sales"),
        'gross_profit': _lt("Gross profit"),
        'fn_distribution': _lt("Selling and distribution expenses"),
        'fn_administrative': _lt("General and administrative expenses"),
        'fn_other': _lt("Other expenses"),
        'operating_profit': _lt("Operating profit"),
        'finance_income': _lt("Finance income"),
        'finance_costs': _lt("Finance costs"),
        'share_associates': _lt("Share of profit of associates and joint ventures"),
        'pbt': _lt("Profit before tax"),
        'income_tax': _lt("Income tax expense"),
        'profit': _lt("Profit for the year"),
        'oci': _lt("Other comprehensive income"),
        'oci_items': _lt("Items that will not be reclassified to profit or loss"),
        'oci_reclass': _lt("Items that may be reclassified subsequently to profit or loss"),
        'total_oci': _lt("Other comprehensive income for the year"),
        'tci': _lt("Total comprehensive income for the year"),
        # statement of cash flows
        'cf_operating': _lt("Cash flows from operating activities"),
        'cf_pbt': _lt("Profit before tax"),
        'cf_adjustments': _lt("Adjustments for:"),
        'cf_depreciation': _lt("Depreciation and amortisation"),
        'cf_finance_costs': _lt("Finance costs"),
        'cf_finance_income': _lt("Finance income"),
        'cf_share_associates': _lt("Share of profit of associates and joint ventures"),
        'cf_oci': _lt("Other comprehensive income items (non-cash)"),
        'cf_before_wc': _lt("Operating cash flows before changes in working capital"),
        'cf_wc': _lt("Changes in working capital:"),
        'cf_receivables': _lt("(Increase)/decrease in trade and other receivables"),
        'cf_inventories': _lt("(Increase)/decrease in inventories"),
        'cf_prepayments': _lt("(Increase)/decrease in prepayments and other assets"),
        'cf_payables': _lt("Increase/(decrease) in trade and other payables"),
        'cf_contract': _lt("Increase/(decrease) in contract and other liabilities"),
        'cf_eosb': _lt("Increase/(decrease) in employee benefit obligations and provisions"),
        'cf_generated': _lt("Cash generated from operations"),
        'cf_taxes': _lt("Income tax paid"),
        'cf_net_operating': _lt("Net cash from operating activities"),
        'cf_investing': _lt("Cash flows from investing activities"),
        'cf_capex': _lt("Purchase of property, plant and equipment and intangible assets (net of disposals)"),
        'cf_investments': _lt("Investments and deposits (net)"),
        'cf_interest_received': _lt("Finance income received"),
        'cf_net_investing': _lt("Net cash used in investing activities"),
        'cf_financing': _lt("Cash flows from financing activities"),
        'cf_share_capital': _lt("Proceeds from issue of share capital"),
        'cf_borrowings': _lt("Proceeds from / (repayment of) borrowings (net)"),
        'cf_lease': _lt("Payment of lease liabilities"),
        'cf_finance_paid': _lt("Finance costs paid"),
        'cf_dividends': _lt("Dividends paid and other movements in equity"),
        'cf_net_financing': _lt("Net cash from financing activities"),
        'cf_net_change': _lt("Net increase / (decrease) in cash and cash equivalents"),
        'cf_cash_start': _lt("Cash and cash equivalents at the beginning of the year"),
        'cf_cash_end': _lt("Cash and cash equivalents at the end of the year"),
        # statement of changes in equity
        'soce_open': _lt("Balance at %(date)s"),
        'soce_profit': _lt("Profit for the year"),
        'soce_oci': _lt("Other comprehensive income for the year"),
        'soce_tci': _lt("Total comprehensive income for the year"),
        'soce_capital': _lt("Issue of share capital"),
        'soce_dividends': _lt("Dividends"),
        'soce_transfers': _lt("Transfers between reserves and other movements"),
        'soce_close': _lt("Balance at %(date)s"),
        'soce_share_capital': _lt("Share capital"),
        'soce_statutory_reserve': _lt("Statutory reserve"),
        'soce_other_reserves': _lt("Other reserves"),
        'soce_retained_earnings': _lt("Retained earnings"),
        'soce_total': _lt("Total equity"),
        # the income and expenses in the equity of the statement of financial position
        'part_profit': _lt("Profit for the year"),
        'part_brought_forward': _lt("Earnings brought forward"),
        'part_oci': _lt("Accumulated other comprehensive income"),
    }

    # ------------------------------------------------------------------
    # Statement of financial position: an asset line prints a debit positive, the others a credit
    # ------------------------------------------------------------------
    _NCA = [
        ('line', 'ppe', None, 2, ('ppe',)),
        ('line', 'rou', None, 2, ('rou_assets',)),
        ('line', 'investment_property', None, 2, ('investment_property',)),
        ('line', 'goodwill', None, 2, ('goodwill',)),
        ('line', 'intangibles', None, 2, ('intangibles',)),
        ('line', 'equity_investments', None, 2, ('equity_investments',)),
        ('line', 'nc_financial', None, 2, ('nc_financial',)),
        ('line', 'dta', None, 2, ('deferred_tax_assets',)),
        ('line', 'other_nca', None, 2, ('other_nc_assets',)),
    ]
    _CA = [
        ('line', 'inventories', None, 2, ('inventories',)),
        ('line', 'trade_receivables', None, 2, ('trade_receivables',)),
        ('line', 'other_receivables', None, 2, ('other_receivables',)),
        ('line', 'prepayments', None, 2, ('prepayments',)),
        ('line', 'cta', None, 2, ('current_tax_assets',)),
        ('line', 'c_financial', None, 2, ('c_financial',)),
        ('line', 'cash', None, 2, ('cash',)),
    ]
    _EQUITY = [
        ('line', 'share_capital', None, 2, ('share_capital',)),
        ('line', 'statutory_reserve', None, 2, ('statutory_reserve',)),
        ('line', 'other_reserves', None, 2, ('other_reserves',)),
        ('line', 'retained_earnings', None, 2, ('retained_earnings', 'dividends')),
    ]
    _NCL = [
        ('line', 'nc_borrowings', None, 2, ('nc_borrowings',)),
        ('line', 'nc_lease', None, 2, ('nc_lease',)),
        ('line', 'eosb', None, 2, ('eosb',)),
        ('line', 'dtl', None, 2, ('deferred_tax_liab',)),
        ('line', 'nc_provisions', None, 2, ('nc_provisions',)),
        ('line', 'other_ncl', None, 2, ('other_nc_liab',)),
    ]
    _CL = [
        ('line', 'trade_payables', None, 2, ('trade_payables',)),
        ('line', 'other_payables', None, 2, ('other_payables',)),
        ('line', 'contract_liabilities', None, 2, ('contract_liabilities',)),
        ('line', 'c_borrowings', None, 2, ('c_borrowings',)),
        ('line', 'c_lease', None, 2, ('c_lease',)),
        ('line', 'ctl', None, 2, ('current_tax_liab',)),
        ('line', 'c_provisions', None, 2, ('c_provisions',)),
    ]
    FINANCIAL_POSITION = (
        [('title', 'assets', None, 0, None), ('title', 'nca', None, 1, None)] + _NCA
        + [('total', 'total_nca', None, 1, lines_of(_NCA)), ('title', 'ca', None, 1, None)] + _CA
        + [('total', 'total_ca', None, 1, lines_of(_CA)),
           ('total', 'total_assets', None, 0, lines_of(_NCA) + lines_of(_CA)),
           ('title', 'el', None, 0, None), ('title', 'equity', None, 1, None)] + _EQUITY
        + [('total', 'total_equity', None, 1, lines_of(_EQUITY)), ('title', 'ncl', None, 1, None)] + _NCL
        + [('total', 'total_ncl', None, 1, lines_of(_NCL)), ('title', 'cl', None, 1, None)] + _CL
        + [('total', 'total_cl', None, 1, lines_of(_CL)),
           ('total', 'total_liabilities', None, 1, lines_of(_NCL) + lines_of(_CL)),
           ('total', 'total_el', None, 0, lines_of(_EQUITY) + lines_of(_NCL) + lines_of(_CL))])

    # ------------------------------------------------------------------
    # Statement of profit or loss and other comprehensive income: income printed positive, expenses negative (a
    # total adds its lines), unless a line gives its sign
    # ------------------------------------------------------------------
    _TAIL = [
        ('total', 'operating_profit', None, 0, None),
        ('line', 'finance_income', None, 0, ('finance_income',)),
        ('line', 'finance_costs', None, 0, ('finance_costs',)),
        ('line', 'share_associates', None, 0, ('share_associates',)),
        ('total', 'pbt', None, 0, ('operating_profit', 'finance_income', 'finance_costs', 'share_associates')),
        ('line', 'income_tax', None, 0, ('income_tax',)),
        ('total', 'profit', None, 0, ('pbt', 'income_tax')),
        ('title', 'oci', None, 0, None),
        ('line', 'oci_items', None, 1, ('oci_items',)),
        ('line', 'oci_reclass', None, 1, ('oci_reclass',)),
        ('total', 'total_oci', None, 0, ('oci_items', 'oci_reclass')),
        ('total', 'tci', None, 0, ('profit', 'total_oci')),
    ]
    _BY_NATURE = [
        ('line', 'revenue', None, 0, ('revenue',)),
        ('line', 'other_income', None, 0, ('other_income',)),
        ('line', 'cost_of_sales', None, 0, ('cost_of_sales',)),
        ('line', 'employee', None, 0, ('employee',)),
        ('line', 'depreciation', None, 0, ('depreciation',)),
        ('line', 'impairment', None, 0, ('impairment',)),
        ('line', 'other_expenses', None, 0, ('other_expenses',)),
    ]
    _BY_FUNCTION = [
        ('line', 'revenue', None, 0, ('revenue',)),
        ('line', 'fn_cost_of_sales', None, 0, ('fn_cost_of_sales',)),
        ('total', 'gross_profit', None, 0, ('revenue', 'fn_cost_of_sales')),
        ('line', 'other_income', None, 0, ('other_income',)),
        ('line', 'fn_distribution', None, 0, ('fn_distribution',)),
        ('line', 'fn_administrative', None, 0, ('fn_administrative',)),
        ('line', 'impairment', None, 0, ('impairment',)),
        ('line', 'fn_other', None, 0, ('fn_other',)),
    ]
    PROFIT_LOSS = {
        'nature': _BY_NATURE + with_operating(_TAIL, lines_of(_BY_NATURE)),
        'function': _BY_FUNCTION + with_operating(_TAIL, (
            'gross_profit', 'other_income', 'fn_distribution', 'fn_administrative', 'impairment', 'fn_other')),
    }

    # ------------------------------------------------------------------
    # Statement of cash flows, indirect method (IAS 7). 'line': extra = (how, balance sheet categories, income and
    # expense categories): 'pbt' the profit before tax (all income and expenses but the TAX_CATEGORIES and the
    # OCI), 'cash_start' the cash at the start, 'add' the income or expense added back, 'less' the cash effect of
    # the change of the balance sheet categories (an asset that grows uses cash) less the income or expense of the
    # line. Every balance sheet category but cash sits in exactly one line and every income or expense once (the
    # adjustments cancel against their investing or financing line), so the net change is the change of the cash.
    # ------------------------------------------------------------------
    _FIXED_ASSETS = ('ppe', 'rou_assets', 'goodwill', 'intangibles')
    CASH_FLOW = [
        ('title', 'cf_operating', None, 0, None),
        ('line', 'cf_pbt', None, 1, ('pbt', (), ())),
        ('title', 'cf_adjustments', None, 1, None),
        ('line', 'cf_depreciation', None, 2, ('add', (), ('depreciation',))),
        ('line', 'cf_finance_costs', None, 2, ('add', (), ('finance_costs',))),
        ('line', 'cf_finance_income', None, 2, ('add', (), ('finance_income',))),
        ('line', 'cf_share_associates', None, 2, ('add', (), ('share_associates',))),
        ('line', 'cf_oci', None, 2, ('less', (), ('oci_items', 'oci_reclass'))),
        ('total', 'cf_before_wc', None, 1, ('cf_pbt', 'cf_depreciation', 'cf_finance_costs', 'cf_finance_income',
                                            'cf_share_associates', 'cf_oci')),
        ('title', 'cf_wc', None, 1, None),
        ('line', 'cf_receivables', None, 2, ('less', ('trade_receivables', 'other_receivables'), ())),
        ('line', 'cf_inventories', None, 2, ('less', ('inventories',), ())),
        ('line', 'cf_prepayments', None, 2, ('less', ('prepayments', 'other_nc_assets'), ())),
        ('line', 'cf_payables', None, 2, ('less', ('trade_payables', 'other_payables'), ())),
        ('line', 'cf_contract', None, 2, ('less', ('contract_liabilities', 'other_nc_liab'), ())),
        ('line', 'cf_eosb', None, 2, ('less', ('eosb', 'nc_provisions', 'c_provisions'), ())),
        ('total', 'cf_generated', None, 1, ('cf_before_wc', 'cf_receivables', 'cf_inventories', 'cf_prepayments',
                                            'cf_payables', 'cf_contract', 'cf_eosb')),
        ('line', 'cf_taxes', None, 1, ('less', ('current_tax_liab', 'current_tax_assets', 'deferred_tax_liab',
                                                'deferred_tax_assets'), ('income_tax',))),
        ('total', 'cf_net_operating', None, 0, ('cf_generated', 'cf_taxes')),
        ('title', 'cf_investing', None, 0, None),
        ('line', 'cf_capex', None, 1, ('less', _FIXED_ASSETS, ('depreciation',))),
        ('line', 'cf_investments', None, 1, ('less', ('investment_property', 'equity_investments', 'nc_financial',
                                                      'c_financial'), ('share_associates',))),
        ('line', 'cf_interest_received', None, 1, ('less', (), ('finance_income',))),
        ('total', 'cf_net_investing', None, 0, ('cf_capex', 'cf_investments', 'cf_interest_received')),
        ('title', 'cf_financing', None, 0, None),
        ('line', 'cf_share_capital', None, 1, ('less', ('share_capital',), ())),
        ('line', 'cf_borrowings', None, 1, ('less', ('nc_borrowings', 'c_borrowings'), ())),
        ('line', 'cf_lease', None, 1, ('less', ('nc_lease', 'c_lease'), ())),
        ('line', 'cf_finance_paid', None, 1, ('less', (), ('finance_costs',))),
        ('line', 'cf_dividends', None, 1, ('less', ('statutory_reserve', 'other_reserves', 'retained_earnings',
                                                    'dividends'), ())),
        ('total', 'cf_net_financing', None, 0, ('cf_share_capital', 'cf_borrowings', 'cf_lease', 'cf_finance_paid',
                                                'cf_dividends')),
        ('total', 'cf_net_change', None, 0, ('cf_net_operating', 'cf_net_investing', 'cf_net_financing')),
        ('line', 'cf_cash_start', None, 0, ('cash_start', ('cash',), ())),
        ('total', 'cf_cash_end', None, 0, ('cf_net_change', 'cf_cash_start')),
    ]

    # ------------------------------------------------------------------
    # Statement of changes in equity: the columns (key, categories; label 'soce_<key>') and the rows of one year
    # (key, label key, kind). The movements of the rows are computed by the report (_ifrs_equity_movements).
    # ------------------------------------------------------------------
    EQUITY_COLUMNS = (
        ('share_capital', ('share_capital',)),
        ('statutory_reserve', ('statutory_reserve',)),
        ('other_reserves', ('other_reserves',)),
        ('retained_earnings', ('retained_earnings', 'dividends')),
    )
    EQUITY_ROWS = (
        ('open', 'soce_open', 'balance'),
        ('profit', 'soce_profit', 'line'),
        ('oci', 'soce_oci', 'line'),
        ('tci', 'soce_tci', 'total'),
        ('capital', 'soce_capital', 'line'),
        ('dividends', 'soce_dividends', 'line'),
        ('transfers', 'soce_transfers', 'line'),
        ('close', 'soce_close', 'balance'),
    )
    # the total comprehensive income row: (row, rows it adds up)
    EQUITY_TCI = ('tci', ('profit', 'oci'))

    # ------------------------------------------------------------------
    # Labels in another language, for the statements printed in two languages: {lang: {English text: text}}.
    # Filled by the country modules (om_l10n_gcc: Arabic).
    # ------------------------------------------------------------------
    TRANSLATIONS = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def bs_categories(cls):
        return tuple(key for key in cls.CATEGORY_LABELS if key not in cls.PL_CATEGORIES)

    @classmethod
    def asset_lines(cls):
        """The lines of the statement of financial position that are assets (printed with the sign of a debit)."""
        assets = set(cls.ASSET_CATEGORIES)
        return {row[1] for row in cls.FINANCIAL_POSITION if row[0] == 'line' and set(row[4]) <= assets}

    @classmethod
    def label(cls, row):
        """The label (lazy translation) of a row."""
        return cls.LABELS[row[2] or row[1]]

    @classmethod
    def category_side(cls, rule, balance):
        """The category of a balance (debit - credit) under ``rule``: a category, or (debit, credit) categories;
        a category that changes side with its balance (SIDES) moves to its other side."""
        if isinstance(rule, tuple):
            return rule[0] if balance >= 0 else rule[1]
        if rule in cls.SIDES:
            return cls.SIDES[rule][0] if balance >= 0 else cls.SIDES[rule][1]
        return rule

    @classmethod
    def fits(cls, rule, earnings):
        """Whether a rule suits an account: an income or expense category for the accounts whose balance starts
        again every year, a balance sheet category for the others."""
        categories = rule if isinstance(rule, tuple) else (rule,)
        allowed = cls.PL_CATEGORIES if earnings else cls.bs_categories()
        return all(category in allowed for category in categories)

    @classmethod
    def problems(cls):
        """What is wrong with the tables of the layout: a category on no line or on two lines of a statement, a
        row whose label is missing. An empty list when the layout is sound."""
        problems = []
        bs = cls.bs_categories()
        placed = [category for row in cls.FINANCIAL_POSITION if row[0] == 'line' for category in row[4]]
        if sorted(placed) != sorted(bs):
            problems.append('financial position: %s' % sorted(set(placed) ^ set(bs) or {
                category for category in placed if placed.count(category) > 1}))
        flows = [category for row in cls.CASH_FLOW if row[0] == 'line' and row[4][0] != 'cash_start'
                 for category in row[4][1]]
        if sorted(flows + ['cash']) != sorted(bs):
            problems.append('cash flow: %s' % sorted(set(flows + ['cash']) ^ set(bs) or {
                category for category in flows if flows.count(category) > 1}))
        for method, rows in cls.PROFIT_LOSS.items():
            lines = [category for row in rows if row[0] == 'line' for category in row[4]]
            if len(lines) != len(set(lines)):
                problems.append('profit or loss (%s): a category on two lines' % method)
            if method == 'nature' and set(lines) != set(cls.PL_CATEGORIES):
                problems.append('profit or loss (nature): %s' % sorted(set(lines) ^ set(cls.PL_CATEGORIES)))
        for rows in [cls.FINANCIAL_POSITION, cls.CASH_FLOW, *cls.PROFIT_LOSS.values()]:
            for row in rows:
                if (row[2] or row[1]) not in cls.LABELS:
                    problems.append('no label for %s' % (row[2] or row[1]))
        return problems
