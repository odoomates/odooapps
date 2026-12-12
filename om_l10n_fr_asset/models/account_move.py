from odoo import api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    derogatory_asset_id = fields.Many2one(
        'account.asset.asset', string='Derogatory Depreciation Of', index='btree_not_null', ondelete='restrict',
        copy=False, readonly=True,
        help="Asset whose derogatory depreciation this entry books.")
    derogatory_amount = fields.Monetary(
        string='Derogatory Depreciation', currency_field='company_currency_id', copy=False, readonly=True,
        help="Change of the derogatory depreciation of the asset: positive for an allowance, negative for a "
             "reversal.")

    @api.ondelete(at_uninstall=False)
    def _unlink_except_derogatory(self):
        if self.env.context.get('om_asset_board_update'):
            return
        for move in self:
            asset = move.derogatory_asset_id
            if asset and move != asset.disposal_move_id and asset.state in ('open', 'paused'):
                raise UserError(self.env._(
                    'The entry %(entry)s books the derogatory depreciation of "%(asset)s": it follows the fiscal plan '
                    'of the asset and cannot be deleted.', entry=move.display_name, asset=asset.name))

    def _reverse_moves(self, default_values_list=None, cancel=False):
        if not default_values_list:
            default_values_list = [{} for _move in self]
        derogatory_moves = self.filtered(lambda m: m.derogatory_asset_id and m.state == 'posted')
        for move, default_values in zip(self, default_values_list, strict=False):
            if move in derogatory_moves:
                default_values.update({
                    'derogatory_asset_id': move.derogatory_asset_id.id,
                    'derogatory_amount': -move.derogatory_amount,
                })
        reverse_moves = super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)
        if not self.env.context.get('om_asset_board_update'):
            # a reversed entry did not happen: the next entries of the fiscal plan take it again
            assets = derogatory_moves.derogatory_asset_id.filtered(
                lambda a: a.derogatory and a.state in ('open', 'paused', 'close') and not a.disposal_date)
            assets._sync_derogatory()
        return reverse_moves
