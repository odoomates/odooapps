from odoo import Command, models

from odoo.addons.account.models.chart_template import template

from .account_tax import WHT_TYPES

# Income Tax Law No. 24 of 2018: a final withholding tax of 5 % of the gross amount of royalties, interest,
# commissions and payments for services to non-residents without a permanent establishment in Qatar. The rate of
# each tax stays editable.
RATE = 5.0
LABELS = {
    'royalties': 'WHT 5% Royalties',
    'technical': 'WHT 5% Technical Fees',
    'interest': 'WHT 5% Interest',
    'commissions': 'WHT 5% Commissions',
    'brokerage': 'WHT 5% Brokerage',
    'directors': "WHT 5% Directors' Fees",
    'attendance': 'WHT 5% Attendance Fees',
    'services': 'WHT 5% Services',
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
    """The withholding taxes of Qatar on payments to non-residents, withheld when the vendor bill is paid and
    credited to Withholding Tax Payable. Installing the module adds them to the companies already on the chart
    'qa'."""
    _inherit = 'account.chart.template'

    @template('qa', 'account.account')
    def _get_qa_wht_account_account(self):
        return {
            'om_qa_wht_payable': {
                'name': 'Withholding Tax Payable',
                'name@ar_001': 'ضريبة الاستقطاع المستحقة',
                'code': '200907',
                'account_type': 'liability_current',
                'reconcile': False,
            },
        }

    @template('qa', 'account.tax.group')
    def _get_qa_wht_account_tax_group(self):
        return {
            'om_qa_tax_group_wht': {
                'name': 'Withholding Tax',
                'name@ar_001': 'ضريبة الاستقطاع',
                'country_id': 'base.qa',
            },
        }

    @template('qa', 'account.tax')
    def _get_qa_wht_account_tax(self):
        taxes = {}
        for sequence, (wht_type, _label) in enumerate(WHT_TYPES):
            taxes['om_qa_wht_%s' % wht_type] = {
                'name': LABELS[wht_type],
                'invoice_label': LABELS[wht_type],
                'type_tax_use': 'purchase',
                'amount_type': 'percent',
                'amount': -RATE,
                'is_withholding_tax': True,
                'tax_group_id': 'om_qa_tax_group_wht',
                'om_qa_wht_type': wht_type,
                'sequence': 100 + sequence,
                'repartition_line_ids': _repartition('om_qa_wht_payable'),
            }
        return taxes
