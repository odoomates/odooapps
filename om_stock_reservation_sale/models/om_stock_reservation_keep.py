from odoo import fields, models


class OmStockReservationKeep(models.Model):
    _inherit = 'om.stock.reservation.keep'

    team_ids = fields.Many2many(
        'crm.team', string='Only for Sales Teams', check_company=True,
        help="The orders of these teams may reserve this quantity.")

    def _get_channel_fields(self):
        return [*super()._get_channel_fields(), 'team_ids']

    def _is_for(self, move):
        return super()._is_for(move) or bool(move._om_reservation_sale_orders().team_id & self.team_ids)
