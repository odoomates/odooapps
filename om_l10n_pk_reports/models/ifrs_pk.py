"""Where the accounts of the Pakistani chart of accounts of Odoo (l10n_pk, chart 'pk') go in the IFRS statements, and
the Pakistani wording of the lines: capital work-in-progress, stock-in-trade, trade debts, tax refunds due from the
Government, accrued mark-up, unpaid and unclaimed dividend, the current portion of non-current liabilities and
taxation - net, as Pakistani companies present them under the Fourth and Fifth Schedules of the Companies Act, 2017.

The accounts go by the template id of the account (the part of its xml id after the company), then by the template id
of the head it sits under (the inactive accounts 1, 11, 111... of the chart), then by the first digits of its code
(accounts added to a company on the chart 'pk' without a head), and last by its type.

The schedules list what to disclose, not one fixed layout: the lines and their order are our reading of them, to be
checked with a local accountant (UNCONFIRMED).
"""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import IfrsLayout, lines_of, template_rules

_lt = LazyTranslate(__name__)


def _with(rows, after, *new_rows):
    """``rows`` with ``new_rows`` inserted after the row of key ``after``."""
    index = next(index for index, row in enumerate(rows) if row[1] == after)
    return rows[:index + 1] + list(new_rows) + rows[index + 1:]


def _with_flows(rows):
    """The rows of the Statement of Cash Flows with the Pakistani categories in the lines of their cash flows."""
    added = {
        # capital work-in-progress is spent like the fixed assets
        'cf_capex': ('cwip',),
        # the mark-up accrued and not paid yet is not a cash flow of the year
        'cf_finance_paid': ('accrued_markup',),
        'cf_borrowings': ('current_portion',),
        'cf_dividends': ('unpaid_dividends',),
    }
    result = []
    for row in rows:
        if row[0] == 'line' and row[1] in added:
            how, categories, earnings = row[4]
            row = row[:4] + ((how, tuple(categories) + added[row[1]], earnings),)
        result.append(row)
    return result


class PakistanLayout(IfrsLayout):
    key = 'pakistan'
    CHARTS = ('pk',)
    COUNTRIES = ('pk',)
    FRAMEWORK_LABELS = {
        'ifrs': _lt("IFRS as notified under the Companies Act, 2017"),
        'ifrs_sme': _lt("IFRS for SMEs as notified under the Companies Act, 2017"),
    }

    # ------------------------------------------------------------------
    # Categories: the generic ones with the Pakistani wording, and four more
    # ------------------------------------------------------------------
    CATEGORY_LABELS = {
        **IfrsLayout.CATEGORY_LABELS,
        'ppe': _lt("Property, plant and equipment (operating fixed assets)"),
        'cwip': _lt("Capital work-in-progress"),
        'nc_financial': _lt("Long-term investments"),
        'other_nc_assets': _lt("Long-term loans, deposits and other non-current assets"),
        'inventories': _lt("Stock-in-trade"),
        'trade_receivables': _lt("Trade debts"),
        'prepayments': _lt("Loans, advances, deposits and prepayments"),
        'current_tax_assets': _lt("Tax refunds due from the Government"),
        'c_financial': _lt("Short-term investments"),
        'cash': _lt("Cash and bank balances"),
        'share_capital': _lt("Issued, subscribed and paid-up capital"),
        'statutory_reserve': _lt("Capital reserves"),
        'other_reserves': _lt("Surplus on revaluation and other reserves"),
        'retained_earnings': _lt("Revenue reserves (unappropriated profit)"),
        'nc_borrowings': _lt("Long-term financing"),
        'eosb': _lt("Deferred liabilities (employee benefits)"),
        'deferred_tax_liab': _lt("Deferred taxation"),
        'trade_payables': _lt("Trade creditors"),
        'other_payables': _lt("Accrued and other liabilities"),
        'contract_liabilities': _lt("Contract liabilities (advances from customers)"),
        'c_borrowings': _lt("Short-term borrowings"),
        'accrued_markup': _lt("Accrued mark-up"),
        'unpaid_dividends': _lt("Unpaid and unclaimed dividend"),
        'current_portion': _lt("Current portion of non-current liabilities"),
        'current_tax_liab': _lt("Taxation - net"),
        'finance_costs': _lt("Finance cost"),
        'income_tax': _lt("Taxation"),
    }
    ASSET_CATEGORIES = IfrsLayout.ASSET_CATEGORIES + ('cwip',)
    SIDES = {
        **IfrsLayout.SIDES,
        'current_tax_assets': ('current_tax_assets', 'current_tax_liab'),
        'current_tax_liab': ('current_tax_assets', 'current_tax_liab'),
    }

    # ------------------------------------------------------------------
    # The accounts of the chart 'pk'
    # ------------------------------------------------------------------
    TEMPLATE_RULES = {
        **IfrsLayout.TEMPLATE_RULES,
        **template_rules(
            'l10n_pk_',
            ppe='1110100 1110300 1110400 1110500 1110600 1110700 1110800 1110900 1111000 1111100 1111200 1111300 '
                '1111400 1111500 1111600 1111700 1111800 group_111',
            cwip='1110200',
            intangibles='1120100 1120200 group_112',
            investment_property='1130100 group_113',
            equity_investments='1140100 1150100 group_114 group_115',
            nc_financial='1160100 group_116',
            other_nc_assets='1170100 1180100 1190100 group_117 group_118 group_119',
            inventories='1210100 1210200 1210300 group_121',
            trade_receivables='1220100 1221100',
            prepayments='1220200 1230100 1230200 1230300 1234000 group_123',
            current_tax_assets='1220300 1220400 1220500 1220700 1220800 1220900 1221000',
            other_receivables='1240100',
            cash='1250500',
            trade_payables='2110100',
            other_payables='2110200 2110300 2110600 2110700 2110800 2110900 2111100 2111300 2111400 2111600',
            contract_liabilities='2110500',
            accrued_markup='2110400',
            current_portion='2120100',
            c_borrowings='group_212',
            c_provisions='2130100 2130200 group_213',
            unpaid_dividends='2140100 2150100 group_214 group_215',
            current_tax_liab='2160100 group_216',
            nc_borrowings='2210100 group_221',
            nc_lease='2210200',
            deferred_tax_liab='2220100 group_222',
            eosb='2230100 group_223',
            nc_provisions='2240100 group_224',
            share_capital='3110100 3110200 group_311',
            statutory_reserve='group_312',
            other_reserves='3120100',
            retained_earnings='3130100 group_313',
            revenue='4110100 4110200 4110300 group_4',
            cost_of_sales='5110100 5110200 6110100 6112300 6112400 6112600 6112700 6114700 group_5',
            employee='6110200 6110300 6114100 6114500',
            impairment='6111700',
            finance_costs='6310100 group_631',
            other_expenses='6310200 8130100 8130200 group_611 group_621 group_813',
            income_tax='6410100 group_641',
            other_income='7110100 7110300 7110400 7110500 7110600 group_7',
            finance_income='7110200',
            depreciation='8110300 8110500 8110700 8110900 8111300 8111400 8111500 8111700 8120100 group_811 '
                         'group_812',
        ),
        # the suspense account of the bank journals: on the side of its balance
        'l10n_pk_1250400': ('other_receivables', 'other_payables'),
    }
    # the selling and distribution expenses of the chart (the other expenses are administrative)
    FUNCTION_TEMPLATES = {
        'l10n_pk_%s' % code: 'distribution' for code in ('6210100', '6210200', '6210300', '6210400')
    }
    # accounts added to a company on the chart 'pk' without a head, by the first digits of their code
    CODE_RULES = {
        '111': 'ppe', '1110200': 'cwip', '112': 'intangibles', '113': 'investment_property',
        '114': 'equity_investments', '115': 'equity_investments', '116': 'nc_financial', '117': 'other_nc_assets',
        '118': 'other_nc_assets', '119': 'other_nc_assets', '121': 'inventories', '123': 'prepayments',
        '125': 'cash', '212': 'c_borrowings', '213': 'c_provisions', '214': 'unpaid_dividends',
        '215': 'unpaid_dividends', '216': 'current_tax_liab', '221': 'nc_borrowings', '222': 'deferred_tax_liab',
        '223': 'eosb', '224': 'nc_provisions', '311': 'share_capital', '312': 'statutory_reserve',
        '313': 'retained_earnings', '4': 'revenue', '5': 'cost_of_sales', '631': 'finance_costs',
        '641': 'income_tax', '7': 'other_income', '811': 'depreciation', '812': 'depreciation',
    }

    # ------------------------------------------------------------------
    # Labels
    # ------------------------------------------------------------------
    LABELS = {
        **IfrsLayout.LABELS,
        # statement of financial position
        'ppe': _lt("Property, plant and equipment"),
        'cwip': _lt("Capital work-in-progress"),
        'nc_financial': _lt("Long-term investments"),
        'other_nca': _lt("Long-term loans, deposits and other assets"),
        'dta': _lt("Deferred taxation"),
        'inventories': _lt("Stock-in-trade"),
        'trade_receivables': _lt("Trade debts"),
        'prepayments': _lt("Loans, advances, deposits and prepayments"),
        'cta': _lt("Tax refunds due from the Government"),
        'c_financial': _lt("Short-term investments"),
        'cash': _lt("Cash and bank balances"),
        'equity': _lt("Share capital and reserves"),
        'share_capital': _lt("Issued, subscribed and paid-up capital"),
        'statutory_reserve': _lt("Capital reserves"),
        'other_reserves': _lt("Surplus on revaluation and other reserves"),
        'retained_earnings': _lt("Revenue reserves - unappropriated profit"),
        'nc_borrowings': _lt("Long-term financing"),
        'eosb': _lt("Deferred liabilities - employee benefits"),
        'dtl': _lt("Deferred taxation"),
        'nc_provisions': _lt("Long-term provisions"),
        'trade_payables': _lt("Trade creditors"),
        'other_payables': _lt("Accrued and other liabilities"),
        'contract_liabilities': _lt("Contract liabilities - advances from customers"),
        'accrued_markup': _lt("Accrued mark-up"),
        'unpaid_dividends': _lt("Unpaid and unclaimed dividend"),
        'c_borrowings': _lt("Short-term borrowings"),
        'current_portion': _lt("Current portion of non-current liabilities"),
        'c_lease': _lt("Current portion of lease liabilities"),
        'ctl': _lt("Taxation - net"),
        # statement of profit or loss
        'revenue': _lt("Revenue - net"),
        'fn_distribution': _lt("Distribution costs"),
        'fn_administrative': _lt("Administrative expenses"),
        'fn_other': _lt("Other operating expenses"),
        'finance_income': _lt("Other income - profit on bank deposits"),
        'finance_costs': _lt("Finance cost"),
        'pbt': _lt("Profit before taxation"),
        'income_tax': _lt("Taxation"),
        # statement of cash flows
        'cf_pbt': _lt("Profit before taxation"),
        'cf_finance_costs': _lt("Finance cost"),
        'cf_finance_income': _lt("Profit on bank deposits"),
        'cf_taxes': _lt("Income tax paid"),
        'cf_capex': _lt("Fixed capital expenditure (net of disposals)"),
        'cf_interest_received': _lt("Profit on bank deposits received"),
        'cf_borrowings': _lt("Long-term and short-term financing (net)"),
        'cf_finance_paid': _lt("Finance cost paid"),
        'cf_dividends': _lt("Dividends paid and other movements in reserves"),
        'cf_cash_start': _lt("Cash and cash equivalents at the beginning of the year"),
        # statement of changes in equity
        'soce_share_capital': _lt("Share capital"),
        'soce_statutory_reserve': _lt("Capital reserves"),
        'soce_other_reserves': _lt("Revaluation surplus and other reserves"),
        'soce_retained_earnings': _lt("Revenue reserves"),
        'part_brought_forward': _lt("Unappropriated profit brought forward"),
    }

    # ------------------------------------------------------------------
    # Statement of financial position: the generic lines and the Pakistani ones
    # ------------------------------------------------------------------
    _NCA = _with(IfrsLayout._NCA, 'ppe', ('line', 'cwip', None, 2, ('cwip',)))
    _CA = IfrsLayout._CA
    _EQUITY = IfrsLayout._EQUITY
    _NCL = IfrsLayout._NCL
    _CL = _with(IfrsLayout._CL, 'contract_liabilities',
                ('line', 'accrued_markup', None, 2, ('accrued_markup',)),
                ('line', 'unpaid_dividends', None, 2, ('unpaid_dividends',)))
    _CL = _with(_CL, 'c_borrowings', ('line', 'current_portion', None, 2, ('current_portion',)))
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

    CASH_FLOW = _with_flows(IfrsLayout.CASH_FLOW)
