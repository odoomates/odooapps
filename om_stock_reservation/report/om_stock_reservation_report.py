from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL, drop_view_if_exists


class OmStockReservationReport(models.Model):
    """ One line for each order, hold and kept-back quantity that wants the stock of a warehouse. """
    _name = 'om.stock.reservation.report'
    _description = 'Reservations'
    _auto = False
    _order = 'product_id, warehouse_id, kind, date, id'
    _rec_name = 'document'
    _depends = {
        'om.stock.reservation.hold': [
            'company_id', 'date_expiry', 'origin', 'partner_id', 'product_id', 'quantity', 'quantity_left', 'state',
            'warehouse_id',
        ],
        'om.stock.reservation.keep': ['company_id', 'note', 'product_id', 'quantity', 'warehouse_id'],
        'product.product': ['product_tmpl_id'],
        'product.template': ['is_storable'],
        'stock.location': ['parent_path', 'warehouse_id'],
        'stock.move': [
            'company_id', 'date', 'location_dest_id', 'location_id', 'origin', 'partner_id', 'picked', 'picking_id',
            'priority', 'product_id', 'product_qty', 'reference', 'state',
        ],
        'stock.move.line': ['move_id', 'picked', 'quantity_product_uom'],
        'stock.picking': ['partner_id'],
        'stock.warehouse': ['lot_stock_id'],
    }

    kind = fields.Selection([
        ('move', 'Order'),
        ('hold', 'Hold'),
        ('keep', 'Kept Back'),
    ], 'Type', readonly=True)
    document = fields.Char(readonly=True)
    origin = fields.Char('Source Document', readonly=True)
    move_id = fields.Many2one('stock.move', readonly=True)
    picking_id = fields.Many2one('stock.picking', 'Transfer', readonly=True)
    hold_id = fields.Many2one('om.stock.reservation.hold', readonly=True)
    keep_id = fields.Many2one('om.stock.reservation.keep', 'Kept-back Quantity', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Customer', readonly=True)
    product_id = fields.Many2one('product.product', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    priority = fields.Selection([('0', 'Normal'), ('1', 'Urgent')], readonly=True)
    demand = fields.Float(digits='Product Unit', readonly=True)
    reserved = fields.Float(digits='Product Unit', readonly=True)
    missing = fields.Float(digits='Product Unit', readonly=True)
    date = fields.Datetime('Scheduled / Until', readonly=True)
    picked = fields.Boolean(readonly=True)
    points = fields.Integer(compute='_compute_points', help="From the priority rules.")

    def init(self):
        drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL(
            'CREATE VIEW %s AS (%s UNION ALL %s UNION ALL %s)',
            SQL.identifier(self._table), self._get_move_query(), self._get_hold_query(), self._get_keep_query()))

    @api.model
    def _get_move_query(self):
        return SQL("""
            SELECT m.id::bigint * 3 AS id, 'move' AS kind, COALESCE(m.reference, m.origin) AS document, m.origin,
                   m.id AS move_id, m.picking_id, NULL::integer AS hold_id, NULL::integer AS keep_id,
                   COALESCE(m.partner_id, p.partner_id) AS partner_id, m.product_id, w.id AS warehouse_id,
                   m.company_id, COALESCE(m.priority, '0') AS priority, m.product_qty AS demand,
                   COALESCE(l.quantity, 0) AS reserved,
                   GREATEST(m.product_qty - COALESCE(l.quantity, 0), 0) AS missing, m.date,
                   COALESCE(m.picked, FALSE) OR COALESCE(l.picked, FALSE) AS picked
              FROM stock_move m
              JOIN product_product pp ON pp.id = m.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id AND pt.is_storable
              JOIN stock_location source ON source.id = m.location_id
              JOIN stock_warehouse w ON w.id = source.warehouse_id
              JOIN stock_location stock ON stock.id = w.lot_stock_id
              JOIN stock_location dest ON dest.id = m.location_dest_id
         LEFT JOIN stock_picking p ON p.id = m.picking_id
         LEFT JOIN LATERAL (
                       SELECT SUM(sml.quantity_product_uom) AS quantity, BOOL_OR(sml.picked) AS picked
                         FROM stock_move_line sml
                        WHERE sml.move_id = m.id
                   ) l ON TRUE
             WHERE m.state IN ('confirmed', 'partially_available', 'assigned')
               AND source.parent_path LIKE stock.parent_path || '%%'
               AND dest.parent_path NOT LIKE stock.parent_path || '%%'
        """)

    @api.model
    def _get_hold_query(self):
        return SQL("""
            SELECT h.id::bigint * 3 + 1, 'hold', h.origin, NULL, NULL::integer, NULL::integer, h.id, NULL::integer,
                   h.partner_id, h.product_id, h.warehouse_id, h.company_id, '0', h.quantity, h.quantity_left, 0,
                   h.date_expiry, FALSE
              FROM om_stock_reservation_hold h
             WHERE h.state = 'active' AND h.date_expiry > now() AT TIME ZONE 'UTC'
        """)

    @api.model
    def _get_keep_query(self):
        return SQL("""
            SELECT k.id::bigint * 3 + 2, 'keep', k.note, NULL, NULL::integer, NULL::integer, NULL::integer, k.id,
                   NULL::integer, k.product_id, k.warehouse_id, k.company_id, '0', k.quantity, k.quantity, 0,
                   NULL::timestamp, FALSE
              FROM om_stock_reservation_keep k
        """)

    @api.depends('move_id')
    def _compute_points(self):
        points = self.move_id._om_reservation_points()
        for line in self:
            line.points = points.get(line.move_id.id, 0)

    def action_open(self):
        self.ensure_one()
        record = self.hold_id or self.keep_id or self.move_id._om_reservation_document() or self.move_id
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'views': [(False, 'form')],
        }

    def action_move(self):
        """ Give this reservation, or a part of it, to another order. """
        self.ensure_one()
        if self.kind == 'keep':
            raise UserError(self.env._("A kept-back quantity is not a reservation. Change it in its own list."))
        return {
            'name': self.env._("Move Reservation"),
            'type': 'ir.actions.act_window',
            'res_model': 'om.stock.reservation.move',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_source_move_id': self.move_id.id,
                'default_source_hold_id': self.hold_id.id,
                'default_back_to_screen': bool(self.env.context.get('om_reservation_screen')),
            },
        }

    def action_release(self):
        self.ensure_one()
        self.hold_id.action_release()
        if self.env.context.get('om_reservation_screen'):
            return self.env['om.stock.reservation.screen']._open(self.product_id, self.warehouse_id)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
