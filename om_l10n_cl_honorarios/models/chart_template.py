from odoo import Command, models

from odoo.addons.account.models.chart_template import template

from .rates import OWN_YEARS, RATES, TAX_GROUP


class AccountChartTemplate(models.AbstractModel):
    """The second category withholding taxes of 2027 and 2028, built like those of the Chilean localization (same tax
    group, account 210740 and tax grids). Installing the module adds them to the companies already on the chart
    'cl'; a company whose localization already has the tax of the year is left as it is."""
    _inherit = 'account.chart.template'

    @template('cl', 'account.tax')
    def _get_cl_honorarios_account_tax(self):
        taxes = {}
        Tag = self.env['account.account.tag']
        country = self.env.ref('base.cl')
        base_tags = [Command.set(Tag._get_tax_tags('Base Retención Segunda Categoría', country.id).ids)]
        tax_tags = [Command.set(Tag._get_tax_tags('Retención Segunda Categoría', country.id).ids)]
        for year in OWN_YEARS:
            if self.ref('I_IR2C_%s' % year, raise_if_not_found=False):
                continue
            rate = RATES[year]
            label = ('%s' % rate).rstrip('0').rstrip('.')
            taxes['om_cl_I_IR2C_%s' % year] = {
                'name': '%s%% WH' % label,
                'name@es': '%s%% Ret. 2da %s' % (label.replace('.', ','), year),
                'description': 'Withholding 2nd Category %s' % year,
                'description@es': 'Ret. 2da Categoría %s' % year,
                'invoice_label': 'Ret. 2da %s' % year,
                'invoice_label@es': 'Ret. 2da %s' % year,
                'amount': -rate,
                'amount_type': 'percent',
                'type_tax_use': 'purchase',
                'l10n_cl_sii_code': 15,
                'tax_group_id': TAX_GROUP,
                'sequence': 2,
                'repartition_line_ids': [
                    Command.create({'document_type': 'invoice', 'repartition_type': 'base', 'factor_percent': 100,
                                    'tag_ids': base_tags}),
                    Command.create({'document_type': 'invoice', 'repartition_type': 'tax', 'factor_percent': 100,
                                    'tag_ids': tax_tags, 'account_id': 'account_210740'}),
                    Command.create({'document_type': 'refund', 'repartition_type': 'base', 'factor_percent': 100,
                                    'tag_ids': base_tags}),
                    Command.create({'document_type': 'refund', 'repartition_type': 'tax', 'factor_percent': 100,
                                    'tag_ids': tax_tags, 'account_id': 'account_210740'}),
                ],
            }
        return taxes
