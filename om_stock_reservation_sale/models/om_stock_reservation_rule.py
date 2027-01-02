from odoo import fields, models


class OmStockReservationRule(models.Model):
    _inherit = 'om.stock.reservation.rule'

    team_ids = fields.Many2many('crm.team', string='Sales Teams', check_company=True)
    amount_min = fields.Monetary('Order Value From', help="Untaxed amount of the sales order.")
    currency_id = fields.Many2one(related='company_id.currency_id')

    def _match(self, move):
        if not super()._match(move):
            return False
        if not self.team_ids and not self.amount_min:
            return True
        orders = move._om_reservation_sale_orders()
        if self.team_ids and not orders.team_id & self.team_ids:
            return False
        return not self.amount_min or any(
            self.currency_id.compare_amounts(
                order.currency_id._convert(
                    order.amount_untaxed, self.currency_id, self.company_id, order.date_order or fields.Date.today()),
                self.amount_min) >= 0
            for order in orders)
