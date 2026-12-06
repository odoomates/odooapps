from odoo import Command, models

from odoo.addons.account.models.chart_template import template

# key: (section, short name, ATL rate, non-ATL rate), generated with the section data (FBR rate card, tax year 2027)
SECTION_RATES = {
    'goods_company': ('153(1)(a)', 'Supply of goods - companies', 5.0, 10.0),
    'goods_other': ('153(1)(a)', 'Supply of goods - other than companies', 5.5, 11.0),
    'goods_rice': ('153(1)(a)', 'Sale of rice, cotton seed or edible oils', 1.5, 3.0),
    'goods_toll_company': ('153(1)(a)', 'Toll manufacturing - companies', 9.0, 18.0),
    'goods_toll_other': ('153(1)(a)', 'Toll manufacturing - other than companies', 11.0, 22.0),
    'services_other': ('153(1)(b)', 'Services - general', 14.0, 28.0),
    'services_specified': ('153(1)(b)', 'Services - certain services', 7.0, 14.0),
    'services_it': ('153(1)(b)', 'IT and IT enabled services', 4.0, 8.0),
    'services_professional': ('153(1)(b)', 'Independent professional services', 15.0, 30.0),
    'services_media': ('153(1)(b)', 'Advertising services of electronic and print media', 1.5, 3.0),
    'services_port': ('153(1)(b)', 'Terminal and port operating services - companies', 12.0, 24.0),
    'contracts_company': ('153(1)(c)', 'Contracts - companies', 7.5, 15.0),
    'contracts_other': ('153(1)(c)', 'Contracts - other than companies', 8.0, 16.0),
    'contracts_sports': ('153(1)(c)', 'Contracts - sportspersons', 15.0, 30.0),
    'rent_company': ('155', 'Rent of immovable property - companies', 15.0, 30.0),
    'petroleum': ('156A', 'Commission or discount on petroleum products', 12.0, 24.0),
    'brokerage_advertising': ('233', 'Brokerage or commission - advertising agents', 10.0, 20.0),
    'brokerage_life': ('233', 'Commission of life insurance agents below Rs. 0.5 million a year', 8.0, 16.0),
    'brokerage_other': ('233', 'Brokerage or commission - others', 12.0, 24.0),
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


def _rate(rate):
    return ('%.2f' % rate).rstrip('0').rstrip('.')


class AccountChartTemplate(models.AbstractModel):
    """The income tax withholding taxes of the sections of the Income Tax Ordinance, 2001, one at the ATL rate and one
    at the non-ATL rate per section, withheld when the vendor bill is paid and credited to Income tax Withholding
    Payable. Installing the module adds them to the companies already on the chart 'pk'."""
    _inherit = 'account.chart.template'

    @template('pk', 'account.tax')
    def _get_pk_wht_account_tax(self):
        taxes = {}
        for sequence, (key, (code, name, rate_atl, rate_non_atl)) in enumerate(SECTION_RATES.items()):
            for kind, rate in (('atl', rate_atl), ('non_atl', rate_non_atl)):
                if kind == 'non_atl' and (not rate or rate == rate_atl):
                    continue
                label = 'WHT %s %s%%%s' % (code, _rate(rate), ' Non-ATL' if kind == 'non_atl' else '')
                taxes['om_pk_wht_%s_%s' % (key, kind)] = {
                    'name': label,
                    'invoice_label': label,
                    'description': name,
                    'type_tax_use': 'purchase',
                    'amount_type': 'percent',
                    'amount': -rate,
                    'is_withholding_tax': True,
                    'active': kind == 'atl',
                    'tax_group_id': 'tax_group_pk_income_wh',
                    'om_pk_wht_section_id': 'om_l10n_pk_wht.section_%s' % key,
                    'om_pk_wht_kind': kind,
                    'sequence': 100 + sequence,
                    'repartition_line_ids': _repartition('l10n_pk_2111600'),
                }
        return taxes
