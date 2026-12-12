from odoo import models
from odoo.exceptions import UserError


class AssetModify(models.TransientModel):
    _inherit = 'asset.modify'

    def _check_modification(self):
        res = super()._check_modification()
        asset = self.asset_id
        if asset.derogatory and asset.currency_id.compare_amounts(
                self.new_depreciable_value + self.new_salvage_value, self.value_at_date + asset.salvage_value):
            raise UserError(self.env._(
                '"%s" has a derogatory depreciation: its book value cannot be changed by a re-evaluation or a value '
                'increase yet. Change its duration only.', asset.name))
        return res
