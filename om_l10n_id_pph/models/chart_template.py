from odoo import Command, models

from odoo.addons.account.models.chart_template import template

# xml id: (name, use, rate %, tax account of the chart 'id', tax object code). The rates are those of the Coretax
# reference list of the tax object codes; PPh 26 is the rate without a tax treaty (a treaty rate comes from the SKD
# facility of the recipient).
PPH_TAXES = {
    'om_id_pph23_2_services': ('PPh 23 2% Services', 'purchase', 2, 'l10n_id_21210030', '24-104-01'),
    'om_id_pph23_2_rent': ('PPh 23 2% Rent of Assets', 'purchase', 2, 'l10n_id_21210030', '24-100-02'),
    'om_id_pph23_15_royalty': ('PPh 23 15% Royalties', 'purchase', 15, 'l10n_id_21210030', '24-103-01'),
    'om_id_pph23_15_interest': ('PPh 23 15% Interest', 'purchase', 15, 'l10n_id_21210030', '24-102-01'),
    'om_id_pph23_15_dividend': ('PPh 23 15% Dividends', 'purchase', 15, 'l10n_id_21210030', '24-101-01'),
    'om_id_pph42_10_rent': ('PPh 4(2) 10% Land and Building Rent', 'purchase', 10, 'l10n_id_21210050',
                            '28-403-02'),
    'om_id_pph42_175_construction': ('PPh 4(2) 1.75% Construction (Small Qualification)', 'purchase', 1.75,
                                     'l10n_id_21210050', '28-409-22'),
    'om_id_pph42_265_construction': ('PPh 4(2) 2.65% Construction (Other Qualification)', 'purchase', 2.65,
                                     'l10n_id_21210050', '28-409-24'),
    'om_id_pph42_4_construction': ('PPh 4(2) 4% Construction (No Certificate)', 'purchase', 4, 'l10n_id_21210050',
                                   '28-409-23'),
    'om_id_pph42_35_consultancy': ('PPh 4(2) 3.5% Construction Consultancy', 'purchase', 3.5, 'l10n_id_21210050',
                                   '28-409-27'),
    'om_id_pph42_6_consultancy': ('PPh 4(2) 6% Construction Consultancy (No Certificate)', 'purchase', 6,
                                  'l10n_id_21210050', '28-409-28'),
    'om_id_pph22_15_purchase': ('PPh 22 1.5% Purchases', 'purchase', 1.5, 'l10n_id_21210020', '22-900-01'),
    'om_id_pph26_20_services': ('PPh 26 20% Services', 'purchase', 20, 'l10n_id_21210060', '27-104-01'),
    'om_id_pph26_20_royalty': ('PPh 26 20% Royalties', 'purchase', 20, 'l10n_id_21210060', '27-103-01'),
    'om_id_pph26_20_interest': ('PPh 26 20% Interest', 'purchase', 20, 'l10n_id_21210060', '27-102-01'),
    'om_id_pph26_20_dividend': ('PPh 26 20% Dividends', 'purchase', 20, 'l10n_id_21210060', '27-101-01'),
    # withheld by the customers: a prepaid tax of the company (credited in its annual return)
    'om_id_pph23_2_sale': ('PPh 23 2% Withheld by Customer', 'sale', 2, 'l10n_id_11510030', '24-104-01'),
    'om_id_pph22_15_sale': ('PPh 22 1.5% Collected by Customer', 'sale', 1.5, 'l10n_id_11510020', '22-900-01'),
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
    """The income tax withholding taxes (PPh 4(2), 22, 23, 26) on the payable accounts of the Indonesian chart of
    accounts, withheld when the vendor bill is paid, and the PPh withheld by customers on the prepaid tax accounts.
    Installing the module adds them to the companies already on the chart 'id'."""
    _inherit = 'account.chart.template'

    @template('id', 'account.tax.group')
    def _get_id_pph_account_tax_group(self):
        return {
            'om_id_pph_tax_group': {'name': 'PPh', 'country_id': 'base.id', 'sequence': 90},
        }

    @template('id', 'account.account')
    def _get_id_pph_account_account(self):
        # the control account of the base lines of the payments with PPh: debited and credited by the same amount
        return {
            'om_id_pph_base_control': {
                'name': 'PPh Withholding Base (Control)',
                'code': '19999990',
                'account_type': 'asset_current',
                'reconcile': False,
            },
        }

    @template('id', 'res.company')
    def _get_id_pph_res_company(self):
        if self.env.company.withholding_tax_base_account_id:
            return {}
        return {self.env.company.id: {'withholding_tax_base_account_id': 'om_id_pph_base_control'}}

    @template('id', 'ir.sequence')
    def _get_id_pph_ir_sequence(self):
        # the internal number of the withholding slips, given on the payment; Coretax gives the official number
        # when the slips are uploaded
        return {
            'om_id_pph_bupot_sequence': {
                'name': 'Indonesian withholding slips (bukti potong)',
                'code': 'om.l10n.id.bupot',
                'prefix': 'BP/%(year)s/',
                'padding': 5,
                'implementation': 'standard',
            },
        }

    @template('id', 'account.tax')
    def _get_id_pph_account_tax(self):
        taxes = {}
        for sequence, (xmlid, (name, use, rate, account, kop)) in enumerate(PPH_TAXES.items()):
            taxes[xmlid] = {
                'name': name,
                'invoice_label': name,
                'type_tax_use': use,
                'amount_type': 'percent',
                'amount': -rate,
                'is_withholding_tax': True,
                'tax_group_id': 'om_id_pph_tax_group',
                'om_id_kop_id': 'om_l10n_id_pph.kop_%s' % kop.replace('-', '_'),
                'withholding_sequence_id': 'om_id_pph_bupot_sequence' if use == 'purchase' else False,
                'sequence': 100 + sequence,
                'repartition_line_ids': _repartition(account),
            }
        return taxes
