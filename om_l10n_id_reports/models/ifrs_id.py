"""Where the accounts of the Indonesian chart of accounts of Odoo (l10n_id, chart 'id', 8-digit codes) go in the
financial statements, and the Indonesian wording of the lines: prepaid taxes (pajak dibayar di muka), taxes payable
(utang pajak), accrued expenses (beban akrual), appropriated and unappropriated retained earnings (saldo laba telah /
belum ditentukan penggunaannya), as Indonesian companies present them under SAK (Standar Akuntansi Keuangan, PSAK
201 Penyajian Laporan Keuangan, converged with IAS 1) and SAK EP (Standar Akuntansi Keuangan Entitas Privat, based on
the IFRS for SMEs, effective 1 January 2025).

The accounts go by the template id of the account (the part of its xml id after the company), then by the first
digits of their code (accounts added to a company on the chart 'id'), and last by their type.

Every label of the statements is defined here, so that the Indonesian translation of this module (i18n/id.po) gives
the Indonesian side of the statements printed in two languages. The lines and their order are our reading of PSAK
201 and of the SAK EP illustrative statements, to be checked with a local accountant (UNCONFIRMED).
"""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import IfrsLayout, lines_of, template_rules

_lt = LazyTranslate(__name__)


def _with(rows, after, *new_rows):
    """``rows`` with ``new_rows`` inserted after the row of key ``after``."""
    index = next(index for index, row in enumerate(rows) if row[1] == after)
    return rows[:index + 1] + list(new_rows) + rows[index + 1:]


def _with_flows(rows, added):
    """The rows of the Statement of Cash Flows with the categories of ``added`` ({line: categories}) in the lines
    of their cash flows."""
    result = []
    for row in rows:
        if row[0] == 'line' and row[1] in added:
            how, categories, earnings = row[4]
            row = row[:4] + ((how, tuple(categories) + added[row[1]], earnings),)
        result.append(row)
    return result


class IndonesiaLayout(IfrsLayout):
    key = 'indonesia'
    CHARTS = ('id',)
    COUNTRIES = ('id',)
    # the labels printed next to the English ones: Indonesian (i18n/id.po of this module)
    SECOND_LANGUAGE = 'id_ID'
    FRAMEWORK_LABELS = {
        'ifrs': _lt("SAK (Indonesian Financial Accounting Standards)"),
        'ifrs_sme': _lt("SAK EP (Financial Accounting Standards for Private Entities)"),
    }
    # the titles of the statements in Indonesian, for the statements printed in two languages
    TRANSLATIONS = {
        'id': {
            'Statement of Financial Position': 'Laporan Posisi Keuangan',
            'Statement of Profit or Loss and Other Comprehensive Income':
                'Laporan Laba Rugi dan Penghasilan Komprehensif Lain',
            'Statement of Cash Flows': 'Laporan Arus Kas',
            'Statement of Changes in Equity': 'Laporan Perubahan Ekuitas',
            'Description': 'Keterangan',
        },
    }

    # ------------------------------------------------------------------
    # Categories: the generic ones with the Indonesian wording, and accrued expenses
    # ------------------------------------------------------------------
    CATEGORY_LABELS = {
        'ppe': _lt("Fixed assets (property, plant and equipment)"),
        'rou_assets': _lt("Right-of-use assets"),
        'investment_property': _lt("Investment property"),
        'goodwill': _lt("Goodwill"),
        'intangibles': _lt("Intangible assets"),
        'equity_investments': _lt("Investments in associates and joint ventures"),
        'nc_financial': _lt("Long-term investments"),
        'deferred_tax_assets': _lt("Deferred tax assets"),
        'other_nc_assets': _lt("Other non-current assets"),
        'inventories': _lt("Inventories"),
        'trade_receivables': _lt("Trade receivables"),
        'other_receivables': _lt("Other receivables"),
        'prepayments': _lt("Prepaid expenses and advances"),
        'current_tax_assets': _lt("Prepaid income taxes (PPh)"),
        'vat_assets': _lt("Prepaid VAT and other taxes"),
        'c_financial': _lt("Short-term investments and time deposits"),
        'cash': _lt("Cash and cash equivalents"),
        'share_capital': _lt("Share capital"),
        'statutory_reserve': _lt("Appropriated retained earnings (reserves)"),
        'other_reserves': _lt("Other equity components"),
        'retained_earnings': _lt("Unappropriated retained earnings"),
        'dividends': _lt("Dividends"),
        'nc_borrowings': _lt("Long-term bank loans"),
        'nc_lease': _lt("Lease liabilities, non-current"),
        'eosb': _lt("Post-employment benefit liabilities"),
        'deferred_tax_liab': _lt("Deferred tax liabilities"),
        'nc_provisions': _lt("Provisions, non-current"),
        'other_nc_liab': _lt("Other non-current liabilities"),
        'trade_payables': _lt("Trade payables"),
        'other_payables': _lt("Other payables"),
        'accrued_expenses': _lt("Accrued expenses"),
        'contract_liabilities': _lt("Advances from customers and unearned revenue"),
        'c_borrowings': _lt("Short-term bank loans (including overdrafts)"),
        'c_lease': _lt("Lease liabilities, current"),
        'current_tax_liab': _lt("Income taxes payable (PPh 25 / 29)"),
        'vat_liab': _lt("VAT and withholding taxes payable"),
        'c_provisions': _lt("Provisions, current"),
        'revenue': _lt("Revenue"),
        'other_income': _lt("Other income"),
        'finance_income': _lt("Finance income"),
        'cost_of_sales': _lt("Cost of revenue"),
        'employee': _lt("Employee benefits expense"),
        'depreciation': _lt("Depreciation and amortisation"),
        'impairment': _lt("Impairment losses on receivables"),
        'other_expenses': _lt("Other operating expenses"),
        'finance_costs': _lt("Finance costs"),
        'share_associates': _lt("Share of profit of associates and joint ventures"),
        'income_tax': _lt("Income tax expense"),
        'oci_items': _lt("Other comprehensive income: not reclassified to profit or loss"),
        'oci_reclass': _lt("Other comprehensive income: may be reclassified to profit or loss"),
    }
    FUNCTION_LABELS = {
        'cost_of_sales': _lt("Cost of revenue"),
        'distribution': _lt("Selling expenses"),
        'administrative': _lt("General and administrative expenses"),
        'other': _lt("Other expenses"),
    }

    # ------------------------------------------------------------------
    # The accounts of the chart 'id'
    # ------------------------------------------------------------------
    TEMPLATE_RULES = {
        **IfrsLayout.TEMPLATE_RULES,
        **template_rules(
            'l10n_id_',
            cash='11110001 11110010 11120004 19999991',
            trade_receivables='11210010 11210011',
            current_tax_assets='11210014 11510020 11510030 11510040',
            vat_assets='11210012 11210013 11210030 11510010',
            prepayments='11210040 11410010 11410020 11410030 11800000',
            other_receivables='11210050',
            inventories='11300180',
            ppe='12210100 12210200 12210210 12210300 12210310 12210320 12210400 12210410 12210420 12210430 '
                '12210500 12210510 12210600 12210610 12210620 12210630 12281200 12281210 12281300 12281310 '
                '12281320 12281400 12281410 12281420 12281430 12281500 12281510 12281600 12281610 12281620 '
                '12281630',
            intangibles='12210700 12281700',
            trade_payables='21100010',
            current_tax_liab='21100014 21210040',
            vat_liab='21100011 21100012 21210010 21210020 21210030 21210050 21210060 21221010',
            other_payables='11210020 21100020 21100030 21100040 22110020 29000000',
            c_borrowings='22110010',
            accrued_expenses='25110010 25110020 25110030 25110040 25110050 25110060 25110070 25110080 25110090 '
                             '25110100 25110110 25110120',
            contract_liabilities='28110010 28110020 28110030',
            share_capital='31100010 31100020 31100030',
            statutory_reserve='31210010',
            other_reserves='31100040 39000000',
            retained_earnings='31510010 31510020 99999900',
            revenue='41000010 42000060 42000070',
            cost_of_sales='51000010 66110100 66110130 66110190',
            employee='61100010 61100020 61100030 61100040 61100050 61100060 61100100 66110270 66110310',
            income_tax='65110070',
            finance_costs='91100010',
            finance_income='81100010 81100020',
            other_income='81100030 81100040 81100050 99900002 99900004',
            other_expenses='91100020 91100030 99900001 99900003',
        ),
        # the bank suspense account of the chart: on the side of its balance
        'l10n_id_11120001': ('other_receivables', 'other_payables'),
    }
    # the selling expenses of the chart (the other expenses are general and administrative)
    FUNCTION_TEMPLATES = {
        'l10n_id_%s' % code: 'distribution' for code in ('65110090', '66110250', '66110260')
    }
    # accounts added to a company on the chart 'id', by the first digits of their 8-digit code
    CODE_RULES = {
        '1111': 'cash', '113': 'inventories', '114': 'prepayments', '115': 'current_tax_assets', '122': 'ppe',
        '2121': 'vat_liab', '2122': 'vat_liab', '2511': 'accrued_expenses',
        '281': 'contract_liabilities', '311': 'share_capital', '315': 'retained_earnings', '4': 'revenue',
        '5': 'cost_of_sales', '671': 'depreciation',
    }

    # ------------------------------------------------------------------
    # Labels (all of them here: the Indonesian translation of this module gives the Indonesian side)
    # ------------------------------------------------------------------
    LABELS = {
        # statement of financial position
        'assets': _lt("ASSETS"),
        'nca': _lt("Non-current assets"),
        'ppe': _lt("Fixed assets - net"),
        'rou': _lt("Right-of-use assets"),
        'investment_property': _lt("Investment property"),
        'goodwill': _lt("Goodwill"),
        'intangibles': _lt("Intangible assets - net"),
        'equity_investments': _lt("Investments in associates and joint ventures"),
        'nc_financial': _lt("Long-term investments"),
        'dta': _lt("Deferred tax assets"),
        'other_nca': _lt("Other non-current assets"),
        'total_nca': _lt("Total non-current assets"),
        'ca': _lt("Current assets"),
        'inventories': _lt("Inventories"),
        'trade_receivables': _lt("Trade receivables"),
        'other_receivables': _lt("Other receivables"),
        'prepayments': _lt("Prepaid expenses and advances"),
        'cta': _lt("Prepaid taxes"),
        'c_financial': _lt("Short-term investments"),
        'cash': _lt("Cash and cash equivalents"),
        'total_ca': _lt("Total current assets"),
        'total_assets': _lt("TOTAL ASSETS"),
        'el': _lt("LIABILITIES AND EQUITY"),
        'equity': _lt("Equity"),
        'share_capital': _lt("Share capital"),
        'statutory_reserve': _lt("Retained earnings - appropriated"),
        'other_reserves': _lt("Other equity components"),
        'retained_earnings': _lt("Retained earnings - unappropriated"),
        'total_equity': _lt("Total equity"),
        'ncl': _lt("Non-current liabilities"),
        'nc_borrowings': _lt("Long-term bank loans"),
        'nc_lease': _lt("Lease liabilities"),
        'eosb': _lt("Post-employment benefit liabilities"),
        'dtl': _lt("Deferred tax liabilities"),
        'nc_provisions': _lt("Long-term provisions"),
        'other_ncl': _lt("Other non-current liabilities"),
        'total_ncl': _lt("Total non-current liabilities"),
        'cl': _lt("Current liabilities"),
        'trade_payables': _lt("Trade payables"),
        'other_payables': _lt("Other payables"),
        'accrued_expenses': _lt("Accrued expenses"),
        'contract_liabilities': _lt("Advances from customers and unearned revenue"),
        'c_borrowings': _lt("Short-term bank loans"),
        'c_lease': _lt("Current portion of lease liabilities"),
        'ctl': _lt("Taxes payable"),
        'c_provisions': _lt("Short-term provisions"),
        'total_cl': _lt("Total current liabilities"),
        'total_liabilities': _lt("Total liabilities"),
        'total_el': _lt("TOTAL LIABILITIES AND EQUITY"),
        # statement of profit or loss and other comprehensive income
        'revenue': _lt("Revenue"),
        'other_income': _lt("Other income"),
        'cost_of_sales': _lt("Cost of goods sold and materials used"),
        'employee': _lt("Employee benefits expense"),
        'depreciation': _lt("Depreciation and amortisation"),
        'impairment': _lt("Impairment losses on receivables"),
        'other_expenses': _lt("Other operating expenses"),
        'fn_cost_of_sales': _lt("Cost of revenue"),
        'gross_profit': _lt("Gross profit"),
        'fn_distribution': _lt("Selling expenses"),
        'fn_administrative': _lt("General and administrative expenses"),
        'fn_other': _lt("Other expenses"),
        'operating_profit': _lt("Operating profit"),
        'finance_income': _lt("Finance income"),
        'finance_costs': _lt("Finance costs"),
        'share_associates': _lt("Share of profit of associates and joint ventures"),
        'pbt': _lt("Profit before income tax"),
        'income_tax': _lt("Income tax expense"),
        'profit': _lt("Profit for the year"),
        'oci': _lt("Other comprehensive income"),
        'oci_items': _lt("Items that will not be reclassified to profit or loss"),
        'oci_reclass': _lt("Items that may be reclassified to profit or loss"),
        'total_oci': _lt("Other comprehensive income for the year"),
        'tci': _lt("Total comprehensive income for the year"),
        # statement of cash flows
        'cf_operating': _lt("Cash flows from operating activities"),
        'cf_pbt': _lt("Profit before income tax"),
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
        'cf_prepayments': _lt("(Increase)/decrease in prepaid expenses, prepaid VAT and other assets"),
        'cf_payables': _lt("Increase/(decrease) in payables, accrued expenses, VAT and taxes withheld"),
        'cf_contract': _lt("Increase/(decrease) in advances from customers and other liabilities"),
        'cf_eosb': _lt("Increase/(decrease) in post-employment benefits and provisions"),
        'cf_generated': _lt("Cash generated from operations"),
        'cf_taxes': _lt("Income taxes paid"),
        'cf_net_operating': _lt("Net cash from operating activities"),
        'cf_investing': _lt("Cash flows from investing activities"),
        'cf_capex': _lt("Acquisition of fixed assets and intangible assets (net of disposals)"),
        'cf_investments': _lt("Investments and time deposits (net)"),
        'cf_interest_received': _lt("Interest received"),
        'cf_net_investing': _lt("Net cash used in investing activities"),
        'cf_financing': _lt("Cash flows from financing activities"),
        'cf_share_capital': _lt("Proceeds from share capital"),
        'cf_borrowings': _lt("Proceeds from / (repayment of) bank loans (net)"),
        'cf_lease': _lt("Payment of lease liabilities"),
        'cf_finance_paid': _lt("Interest paid"),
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
        'soce_transfers': _lt("Appropriation to reserves and other movements"),
        'soce_close': _lt("Balance at %(date)s"),
        'soce_share_capital': _lt("Share capital"),
        'soce_statutory_reserve': _lt("Retained earnings - appropriated"),
        'soce_other_reserves': _lt("Other equity components"),
        'soce_retained_earnings': _lt("Retained earnings - unappropriated"),
        'soce_total': _lt("Total equity"),
        # the income and expenses in the equity of the statement of financial position
        'part_profit': _lt("Profit for the year"),
        'part_brought_forward': _lt("Retained earnings brought forward"),
        'part_oci': _lt("Accumulated other comprehensive income"),
    }

    ASSET_CATEGORIES = IfrsLayout.ASSET_CATEGORIES + ('vat_assets',)
    SIDES = {
        **IfrsLayout.SIDES,
        'vat_assets': ('vat_assets', 'vat_liab'),
        'vat_liab': ('vat_assets', 'vat_liab'),
    }

    # ------------------------------------------------------------------
    # Statement of financial position: the generic lines, accrued expenses, and the taxes on one line each side
    # (prepaid taxes, taxes payable) as Indonesian statements show them
    # ------------------------------------------------------------------
    _NCA = IfrsLayout._NCA
    _CA = [row if row[1] != 'cta' else row[:4] + (('current_tax_assets', 'vat_assets'),) for row in IfrsLayout._CA]
    _EQUITY = IfrsLayout._EQUITY
    _NCL = IfrsLayout._NCL
    _CL = _with([row if row[1] != 'ctl' else row[:4] + (('current_tax_liab', 'vat_liab'),) for row in IfrsLayout._CL],
                'other_payables', ('line', 'accrued_expenses', None, 2, ('accrued_expenses',)))
    FINANCIAL_POSITION = (
        [('title', 'assets', None, 0, None), ('title', 'ca', None, 1, None)] + _CA
        + [('total', 'total_ca', None, 1, lines_of(_CA)), ('title', 'nca', None, 1, None)] + _NCA
        + [('total', 'total_nca', None, 1, lines_of(_NCA)),
           ('total', 'total_assets', None, 0, lines_of(_CA) + lines_of(_NCA)),
           ('title', 'el', None, 0, None), ('title', 'cl', None, 1, None)] + _CL
        + [('total', 'total_cl', None, 1, lines_of(_CL)), ('title', 'ncl', None, 1, None)] + _NCL
        + [('total', 'total_ncl', None, 1, lines_of(_NCL)),
           ('total', 'total_liabilities', None, 1, lines_of(_CL) + lines_of(_NCL)),
           ('title', 'equity', None, 1, None)] + _EQUITY
        + [('total', 'total_equity', None, 1, lines_of(_EQUITY)),
           ('total', 'total_el', None, 0, lines_of(_CL) + lines_of(_NCL) + lines_of(_EQUITY))])

    # VAT and the taxes withheld from others are working capital; only the income taxes are taxes paid
    CASH_FLOW = _with_flows(IfrsLayout.CASH_FLOW, {'cf_payables': ('accrued_expenses', 'vat_liab'),
                                                   'cf_prepayments': ('vat_assets',)})
