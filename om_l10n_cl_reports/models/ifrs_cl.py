"""Where the accounts of the Chilean chart of accounts of Odoo (l10n_cl, chart 'cl') go in the IFRS statements
(Estado de situación financiera, Estado de resultados, Estado de flujos de efectivo, Estado de cambios en el
patrimonio). Chilean companies report under full IFRS or IFRS for SMEs, as adopted by the Colegio de Contadores de
Chile and the CMF.

The accounts go by the template id of the account (the part of its xml id after the company), then by its type. The
VAT, PPM and other monthly tax balances with the SII are current tax assets and liabilities or other receivables and
payables; the first category income tax is the current tax.
"""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import IfrsLayout, template_rules

_lt = LazyTranslate(__name__)


class ChileLayout(IfrsLayout):
    key = 'chile'
    CHARTS = ('cl',)
    COUNTRIES = ('cl',)
    FRAMEWORK_LABELS = {
        'ifrs': _lt("IFRS as adopted in Chile"),
        'ifrs_sme': _lt("IFRS for SMEs as adopted in Chile"),
    }
    TEMPLATE_RULES = {
        **IfrsLayout.TEMPLATE_RULES,
        **template_rules(
            'account_',
            cash='11700',
            c_financial='110210 110220 110540',
            trade_receivables='110310 110315 110420 110421 11410 110430 110440 110450 120110 120120',
            prepayments='11320 110530 110550 110560 110585 110590 110810 110820',
            other_receivables='110510 110520 110570 110910 110920 111010 111110 111210 111310 111410 110830',
            inventories='110610 110612 110615 110620 110630 110640 110650 110660 110670',
            current_tax_assets='110580 110710 110715 110720 110740 110750 110760 210761',
            ppe='110625 110730 121110 121120 121130 121140 121210 121310 121320 121330 150405',
            intangibles='130110 130112 130114 130116',
            equity_investments='130120 130160',
            nc_financial='130130 130140 130150 190110 190210 190310 190410',
            c_borrowings='210110 210120 210140 210160 210170 220130',
            c_lease='210150',
            nc_lease='220120',
            trade_payables='210190 210210 210230 210310 210320 210330 210520',
            contract_liabilities='210220',
            other_payables='210180 210195 210410 210420 210430 210440 210450 210510 210550 210560 210620 210711 '
                           '210715 210730 210740 220330 290220',
            current_tax_liab='210610 210710 210720 210750 210760',
            eosb='210565 220210',
            other_nc_liab='220310 290110 290210 290230',
            deferred_tax_liab='220320',
            share_capital='230110 230120 230130 230140',
            statutory_reserve='230250 230260',
            other_reserves='230210 230220 230230 230240 230270 230280',
            retained_earnings='230290 230300 230310 230510',
            revenue='310110 310115 310120 310122 310125 310130 310140',
            other_income='320210 320225 320230 320240 320245 320250 320255 320260 320265 320270 320275 320280 '
                         '320285',
            finance_income='320220 320235',
            cost_of_sales='410230 410231 410232 410233 410235 410240 410245 410250 410255 603100',
            employee='410110 410115 410120 410125 410170 410175',
            depreciation='420120 420140',
            finance_costs='410190',
            income_tax='410210',
            other_expenses='410130 410135 410140 410141 410145 410150 410151 410152 410155 410156 410157 410158 '
                           '410160 410165 410180 410181 410182 410184 410185 410186 410187 410188 410189 410195 '
                           '410200 410205 410215 410220 410225 420110 420150 420220 440210',
        ),
    }
    # the selling expenses of the chart (the other expenses are administrative)
    FUNCTION_TEMPLATES = {'account_%s' % code: 'distribution' for code in ('410151', '410152')}
    LABELS = {
        **IfrsLayout.LABELS,
        'cta': _lt("Current tax assets (VAT credit, PPM)"),
        'ctl': _lt("Current tax liabilities (VAT debit, first category tax)"),
    }
