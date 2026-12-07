"""Where the accounts of the Kenyan chart of accounts of Odoo (l10n_ke, chart 'ke') go in the IFRS statements, and
the Kenyan wording of a few lines. Kenyan companies report under IFRS, or IFRS for SMEs, as adopted by ICPAK under
the Companies Act, 2015.

The accounts go by the template id of the account (the part of its xml id after the company), then by its type. The
VAT and withholding balances with KRA are other receivables and payables; the corporation tax is the current tax.
"""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import IfrsLayout, template_rules

_lt = LazyTranslate(__name__)


class KenyaLayout(IfrsLayout):
    key = 'kenya'
    CHARTS = ('ke',)
    COUNTRIES = ('ke',)
    FRAMEWORK_LABELS = {
        'ifrs': _lt("IFRS as adopted in Kenya (Companies Act, 2015)"),
        'ifrs_sme': _lt("IFRS for SMEs as adopted in Kenya (Companies Act, 2015)"),
    }
    TEMPLATE_RULES = {
        **IfrsLayout.TEMPLATE_RULES,
        **template_rules(
            'ke',
            intangibles='0010 0020',
            ppe='0030 0040 0050 0060 0070',
            nc_financial='0080',
            other_nc_assets='0090',
            inventories='1001 100110 100120 1002 1003',
            trade_receivables='1100 110010 1101 2105',
            other_receivables='1102 1110 1111 1120 112001 2107',
            prepayments='1103 120011',
            trade_payables='2100 2101',
            other_payables='2102 2103 21055 2106 2200 2201 2202 2203 220301 2210 2220 2230 2231 2232 2233 2234 '
                           '2235',
            c_borrowings='2104',
            contract_liabilities='211000',
            current_tax_liab='2240',
            nc_borrowings='2300 2310 2320',
            share_capital='3000 3010 3040',
            other_reserves='3020 3030',
            revenue='4001 4002 4003 4004 4007',
            finance_income='4005 4006',
            other_income='400710 4008 4010',
            cost_of_sales='5001 5002 5003 5004 500105',
            employee='5105 5107 5108 5109 510910 510920 510930 5110',
            depreciation='5201 5202 5203 5204 5205 5206 5207',
            impairment='5136',
            finance_costs='5137',
            income_tax='5143',
            other_expenses='5101 5102 5103 5104 5106 5111 5112 5113 5114 5115 5116 5117 5118 5119 5120 5121 5122 '
                           '5123 5124 5125 5126 5127 5128 5129 5130 5131 5132 5133 5134 5135 5138 5139 5140 5141 '
                           '5142 5144 5145 5146 5147',
        ),
    }
    # the selling and distribution expenses of the chart (the other expenses are administrative)
    FUNCTION_TEMPLATES = {'ke%s' % code: 'distribution' for code in ('5101', '5102', '5103', '5104', '5105', '5106')}
    LABELS = {
        **IfrsLayout.LABELS,
        'cta': _lt("Current income tax recoverable"),
        'ctl': _lt("Current income tax (corporation tax) payable"),
    }
