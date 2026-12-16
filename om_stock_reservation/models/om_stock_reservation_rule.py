from datetime import timedelta

from odoo import fields, models


class OmStockReservationRule(models.Model):
    _name = 'om.stock.reservation.rule'
    _description = 'Reservation Priority Rule'
    _order = 'sequence, id'
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    points = fields.Integer(
        default=10, required=True,
        help="The points of all the rules that match an order are added. The order with the most points is first.")
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    warehouse_ids = fields.Many2many('stock.warehouse', string='Warehouses', check_company=True)
    picking_type_ids = fields.Many2many('stock.picking.type', string='Operations', check_company=True)
    partner_ids = fields.Many2many(
        'res.partner', string='Customers', help="The contacts and addresses of these customers are included.")
    partner_category_ids = fields.Many2many(
        'res.partner.category', string='Customer Tags', help="One of these tags, on the contact or on its company.")
    product_categ_ids = fields.Many2many(
        'product.category', string='Product Categories', help="Their subcategories are included.")
    starred = fields.Boolean(help="Only the transfers marked as urgent.")
    use_deadline = fields.Boolean('Promised Soon', help="Only what is promised within a number of days, or late.")
    deadline_days = fields.Integer('Days Before the Promised Date', default=2)

    def _get_points(self, moves):
        """ :return: dict move id -> points, for the moves that match at least one rule """
        points = {}
        for rule in self:
            for move in moves.filtered(rule._match):
                points[move.id] = points.get(move.id, 0) + rule.points
        return points

    def _match(self, move):
        self.ensure_one()
        if self.company_id != move.company_id:
            return False
        if self.warehouse_ids and move._om_reservation_warehouse() not in self.warehouse_ids:
            return False
        if self.picking_type_ids and move.picking_type_id not in self.picking_type_ids:
            return False
        if self.starred and move.priority != '1':
            return False
        if self.product_categ_ids and not any(
            move.product_id.categ_id._child_of(category) for category in self.product_categ_ids
        ):
            return False
        if self.use_deadline and (
            not move.date_deadline
            or move.date_deadline > fields.Datetime.now() + timedelta(days=self.deadline_days)
        ):
            return False
        partner = move._om_reservation_partner()
        commercial_partner = partner.commercial_partner_id
        if self.partner_ids and commercial_partner not in self.partner_ids.commercial_partner_id:
            return False
        tags = partner.category_id | commercial_partner.category_id
        return not self.partner_category_ids or bool(tags & self.partner_category_ids)
