from odoo import Command, models

from odoo.addons.account.models.chart_template import template

# key: (type, rate, label), the rates of the income tax withheld by a resident payer (Income Tax Act, Third Schedule,
# as published by KRA): 5 % management, professional and training fees, 3 % contractual fees, 10 % rent of
# immovable property, 7.5 % residential rental income (appointed agents), 20 % management or professional fees paid
# to non-residents
RATES = {
    'professional_5': ('professional', 5.0, 'WHT 5% Professional'),
    'contractual_3': ('contractual', 3.0, 'WHT 3% Contractual'),
    'rent_10': ('rent_commercial', 10.0, 'WHT 10% Rent'),
    'rent_residential_7_5': ('rent_residential', 7.5, 'WHT 7.5% Residential Rent'),
    'non_resident_20': ('non_resident', 20.0, 'WHT 20% Non-Resident'),
}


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
    """The income tax withholding taxes of Kenya, withheld when the vendor bill is paid and credited to Withholding
    Tax Payable. Installing the module adds them to the companies already on the chart 'ke'."""
    _inherit = 'account.chart.template'

    @template('ke', 'account.tax')
    def _get_ke_wht_account_tax(self):
        taxes = {}
        for sequence, (key, (wht_type, rate, label)) in enumerate(RATES.items()):
            taxes['om_ke_wht_%s' % key] = {
                'name': label,
                'invoice_label': label,
                'type_tax_use': 'purchase',
                'amount_type': 'percent',
                'amount': -rate,
                'is_withholding_tax': True,
                'tax_group_id': 'tax_group_withholding',
                'om_ke_wht_type': wht_type,
                'sequence': 100 + sequence,
                'repartition_line_ids': _repartition('ke2203'),
            }
        return taxes
