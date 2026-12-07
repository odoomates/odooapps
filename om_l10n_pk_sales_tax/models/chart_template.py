from odoo import Command, models

from odoo.addons.account.models.chart_template import template

from .account_tax import TEMPLATE_BOXES


def _repartition(account):
    lines = []
    for document_type in ('invoice', 'refund'):
        lines += [
            Command.create({'document_type': document_type, 'repartition_type': 'base', 'factor_percent': 100}),
            Command.create({'document_type': document_type, 'repartition_type': 'tax', 'factor_percent': 100,
                            'account_id': account}),
        ]
    return lines


class AccountChartTemplate(models.AbstractModel):
    """The box of the sales tax return of each tax of the Pakistani chart of accounts, and the sales tax
    withholding taxes of a withholding agent (Eleventh Schedule to the Sales Tax Act, 1990), withheld when the
    vendor bill is paid like the withholding taxes of the Pakistani localization. Installing the module adds them to
    the companies already on the chart 'pk'."""
    _inherit = 'account.chart.template'

    @template('pk', 'account.tax')
    def _get_pk_sales_tax_account_tax(self):
        taxes = {xmlid: {'om_pk_st_box': box} for xmlid, box in TEMPLATE_BOXES.items()}
        # (xml id, rate, name, description): the rate applies to the base entered when the bill is paid, the sales
        # tax shown on the invoice (rows 1, 2, 3 and 5) or the gross value of the supplies (row 4)
        for xmlid, rate, name, description in (
            ('om_pk_st_wh_1_5', 20.0, "ST WH 1/5",
             "Eleventh Schedule, row 1: 1/5 of the sales tax shown on the invoice of an active taxpayer"),
            ('om_pk_st_wh_1_10', 10.0, "ST WH 1/10",
             "Eleventh Schedule, row 2: 1/10 of the sales tax shown on the invoice of an active wholesaler, dealer "
             "or distributor"),
            ('om_pk_st_wh_5_gross', 5.0, "ST WH 5% Gross",
             "Eleventh Schedule, row 4: 5% of the gross value of the supplies of a person other than an active "
             "taxpayer"),
            ('om_pk_st_wh_whole', 100.0, "ST WH Whole Tax",
             "Eleventh Schedule, rows 3 and 5: the whole of the sales tax (supplies of persons other than active "
             "taxpayers to public bodies, advertisement services)"),
        ):
            taxes[xmlid] = {
                'name': name,
                'invoice_label': name,
                'description': description,
                'type_tax_use': 'purchase',
                'amount_type': 'percent',
                'amount': -rate,
                'is_withholding_tax': True,
                'tax_group_id': 'tax_group_pk_sale_wh',
                'om_pk_st_box': 'wh_agent',
                'sequence': 80,
                'repartition_line_ids': _repartition('l10n_pk_2111100'),
            }
        return taxes
