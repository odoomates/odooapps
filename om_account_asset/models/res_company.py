from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    asset_gain_account_id = fields.Many2one(
        'account.account', string='Gain Account on Asset Sale', check_company=True,
        help="Account used to book the gain when an asset is sold above its book value.",
    )
    asset_loss_account_id = fields.Many2one(
        'account.account', string='Loss Account on Asset Disposal', check_company=True,
        help="Account used to book the loss when an asset is sold below its book value or disposed of.",
    )
    asset_disposal_gross = fields.Boolean(
        string='Book Asset Disposals Gross',
        help="Book the sale price of a sold asset and the book value of a sold or disposed asset apart, on the "
             "disposal proceeds and the disposal cost accounts, instead of their difference as a gain or a loss.",
    )
    asset_disposal_proceeds_account_id = fields.Many2one(
        'account.account', check_company=True,
        help="Receives the sale price of a sold asset, when the disposals are booked gross.",
    )
    asset_disposal_cost_account_id = fields.Many2one(
        'account.account', check_company=True,
        help="Receives the book value of a sold or disposed asset, when the disposals are booked gross.",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    asset_gain_account_id = fields.Many2one(
        related='company_id.asset_gain_account_id', readonly=False,
    )
    asset_loss_account_id = fields.Many2one(
        related='company_id.asset_loss_account_id', readonly=False,
    )
    asset_disposal_gross = fields.Boolean(related='company_id.asset_disposal_gross', readonly=False)
    asset_disposal_proceeds_account_id = fields.Many2one(
        related='company_id.asset_disposal_proceeds_account_id', readonly=False,
    )
    asset_disposal_cost_account_id = fields.Many2one(
        related='company_id.asset_disposal_cost_account_id', readonly=False,
    )
