# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    asset_depreciation_ids = fields.One2many('account.asset.depreciation.line', 'move_id',
                                             string='Assets Depreciation Lines')
    asset_increase_id = fields.Many2one(
        'account.asset.asset', string='Value Increase of', copy=False, readonly=True, index='btree_not_null',
        help="Set on the entry raising the gross value of an asset by a re-evaluation.")
    asset_increase_amount = fields.Float(
        string='Value Increase', copy=False, readonly=True,
        help="Technical field: the value added to the asset, in the currency of the asset.")

    def button_cancel(self):
        for move in self:
            # the users of the journal entries may not change the assets
            for line in move.asset_depreciation_ids.sudo():
                line.move_posted_check = False
        return super(AccountMove, self).button_cancel()

    def action_post(self):
        # after the entries are posted: post_lines_and_close_asset() only closes an asset
        # whose depreciation entries are all posted, and the ones of this move are still
        # draft until super() runs, so calling it first never closed anything
        result = super(AccountMove, self).action_post()
        for move in self:
            for depreciation_line in move.asset_depreciation_ids.sudo():
                depreciation_line.post_lines_and_close_asset()
        return result
