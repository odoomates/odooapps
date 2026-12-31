from datetime import timedelta

from odoo import api, fields, models


class AssetTaxAddback(models.TransientModel):
    """ Non-Deductible Depreciation: the depreciation of the assets above their tax deduction ceiling, to add back
    to the taxable result of a fiscal year (e.g. passenger vehicles). Not the derogatory depreciation. """
    _name = 'asset.tax.addback'
    _description = 'Non-Deductible Depreciation'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date(string='Start Date', required=True, default=lambda self: self._default_dates()[0])
    date_to = fields.Date(string='End Date', required=True, default=lambda self: self._default_dates()[1])
    line_ids = fields.One2many('asset.tax.addback.line', 'report_id', readonly=True)

    @api.model
    def _default_dates(self):
        """ The last fiscal year closed: the one before today's """
        today = fields.Date.context_today(self)
        current = self.env.company.compute_fiscalyear_dates(today)
        previous = self.env.company.compute_fiscalyear_dates(current['date_from'] - timedelta(days=1))
        return previous['date_from'], previous['date_to']

    def action_show(self):
        self.ensure_one()
        assets = self.env['account.asset.asset'].with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('tax_ceiling', '>', 0.0), ('type', '=', 'purchase'),
            ('state', 'in', ('open', 'paused', 'close')), ('date', '<=', self.date_to),
        ])
        self.line_ids.unlink()
        rows = assets._get_tax_addback_rows(self.date_from, self.date_to)
        self.env['asset.tax.addback.line'].create([{**row, 'report_id': self.id} for row in rows])
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Non-Deductible Depreciation'),
            'res_model': 'asset.tax.addback.line',
            'view_mode': 'list,pivot',
            'views': [[self.env.ref('om_l10n_fr_asset.view_asset_tax_addback_line_list').id, 'list'],
                      [False, 'pivot']],
            'domain': [('report_id', '=', self.id)],
            'context': {'search_default_group_year': 1},
        }


class AssetTaxAddbackLine(models.TransientModel):
    _name = 'asset.tax.addback.line'
    _description = 'Non-Deductible Depreciation Line'
    _order = 'date_to, asset_id'

    report_id = fields.Many2one('asset.tax.addback', required=True, ondelete='cascade', index=True)
    asset_id = fields.Many2one('account.asset.asset', required=True, ondelete='cascade')
    category_id = fields.Many2one(related='asset_id.category_id', string='Depreciation Model')
    company_id = fields.Many2one(related='asset_id.company_id', string='Company')
    currency_id = fields.Many2one(related='company_id.currency_id', string='Currency')
    gross_value = fields.Monetary(related='asset_id.value', string='Gross Value')
    tax_ceiling = fields.Monetary(related='asset_id.tax_ceiling')
    date_from = fields.Date(string='From', required=True)
    date_to = fields.Date(string='Fiscal Year', required=True, help="Last day of the fiscal year.")
    depreciation = fields.Monetary(string='Accounting Depreciation',
                                   help="Depreciation of the asset posted in the fiscal year.")
    deductible = fields.Monetary(string='Deductible Depreciation',
                                 help="Depreciation x tax deduction ceiling / gross value.")
    addback = fields.Monetary(string='Depreciation to Add Back',
                              help="Depreciation above the ceiling, to add back to the taxable result.")
