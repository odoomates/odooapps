from odoo import api, fields, models


class AssetAcquisition(models.TransientModel):
    _name = 'asset.acquisition'
    _description = 'Asset Acquisition Entry'

    asset_id = fields.Many2one('account.asset.asset', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='asset_id.company_id')
    date = fields.Date(required=True)
    counterpart_account_id = fields.Many2one(
        'account.account', required=True, check_company=True,
        domain="[('id', '!=', asset_account_id)]",
        help="The account the gross value of the asset comes from: the supplier, a capital contribution, a "
             "suspense account...")
    asset_account_id = fields.Many2one(related='asset_id.category_id.account_asset_id')

    @api.model
    def default_get(self, fields):
        res = super().default_get(fields)
        if not res.get('asset_id') and self.env.context.get('active_model') == 'account.asset.asset':
            res['asset_id'] = self.env.context.get('active_id')
        if res.get('asset_id') and 'date' in fields and not res.get('date'):
            res['date'] = self.env['account.asset.asset'].browse(res['asset_id']).date
        return res

    def action_create(self):
        self.ensure_one()
        move = self.asset_id._create_acquisition_move(self.date, self.counterpart_account_id)
        return self.asset_id._open_record_action(move)
