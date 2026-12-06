from odoo import Command, models

from odoo.addons.account.models.chart_template import template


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
    """The CIS accounts and withholding taxes, added to the UK chart of accounts (and the Northern Ireland chart,
    its child). Installing the module adds them to the companies already on these charts."""
    _inherit = 'account.chart.template'

    @template('uk', 'account.account')
    def _get_uk_cis_account_account(self):
        return {
            'om_cis_deductions_payable': {
                'code': '221100', 'name': self.env._("CIS Deductions Payable"), 'account_type': 'liability_current',
                'reconcile': False,
            },
            'om_cis_deductions_suffered': {
                'code': '110500', 'name': self.env._("CIS Deductions Suffered"), 'account_type': 'asset_current',
                'reconcile': False,
            },
            'om_cis_withholding_base': {
                'code': '221900', 'name': self.env._("Withholding Tax Base (CIS)"), 'account_type': 'asset_current',
                'reconcile': False,
            },
        }

    @template('uk', 'account.tax.group')
    def _get_uk_cis_account_tax_group(self):
        return {
            'om_tax_group_cis': {'name': self.env._("CIS"), 'country_id': 'base.uk', 'sequence': 90},
        }

    @template('uk', 'account.tax')
    def _get_uk_cis_account_tax(self):
        taxes = {}
        for xmlid, use, rate, account, label in (
            ('om_cis_purchase_20', 'purchase', 20, 'om_cis_deductions_payable', self.env._("CIS 20%")),
            ('om_cis_purchase_30', 'purchase', 30, 'om_cis_deductions_payable', self.env._("CIS 30%")),
            ('om_cis_sale_20', 'sale', 20, 'om_cis_deductions_suffered', self.env._("CIS 20% Suffered")),
            ('om_cis_sale_30', 'sale', 30, 'om_cis_deductions_suffered', self.env._("CIS 30% Suffered")),
        ):
            taxes[xmlid] = {
                'name': label,
                'invoice_label': label,
                'description': self.env._("Construction Industry Scheme deduction on labour"),
                'type_tax_use': use,
                'amount_type': 'percent',
                'amount': -rate,
                'is_withholding_tax': True,
                'tax_exigibility': 'on_invoice',
                'tax_group_id': 'om_tax_group_cis',
                'sequence': 90,
                'repartition_line_ids': _repartition(account),
            }
        return taxes

    @template('uk', 'res.company')
    def _get_uk_cis_res_company(self):
        company = self.env.company
        values = {
            'om_cis_deductions_account_id': 'om_cis_deductions_payable',
            'om_cis_suffered_account_id': 'om_cis_deductions_suffered',
        }
        # the base account of withholding taxes may be set already (another withholding tax): keep it
        if not company.withholding_tax_base_account_id:
            values['withholding_tax_base_account_id'] = 'om_cis_withholding_base'
        return {company.id: values}
