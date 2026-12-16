from odoo import api, fields, models
from odoo.tools import SQL


class StockMove(models.Model):
    _inherit = 'stock.move'

    # Not stored, see stock.picking. A count is an inventory adjustment: one side of the move is the inventory loss
    # location. Odoo keeps the counts without difference as moves of zero. Relocations are no counts.
    om_count_accuracy = fields.Float(
        string='Count Accuracy (%)', compute='_compute_om_count', compute_sql='_compute_sql_om_count_accuracy',
        compute_sudo=True, aggregator='avg',
        help='100 for a counted quantity equal to the recorded one, 0 for a difference. Other moves are left out of '
             'the averages.')
    om_count_warehouse_id = fields.Many2one(
        'stock.warehouse', string='Counted Warehouse', compute='_compute_om_count',
        compute_sql='_compute_sql_om_count_warehouse_id', compute_sudo=True,
        help='The warehouse of the counted location of an inventory adjustment.')

    @api.depends('is_inventory', 'state', 'quantity', 'location_id', 'location_dest_id')
    def _compute_om_count(self):
        for move in self:
            from_loss = move.location_id.usage == 'inventory'
            is_count = (
                move.is_inventory and move.state == 'done'
                and from_loss != (move.location_dest_id.usage == 'inventory'))
            move.om_count_accuracy = 100.0 if is_count and not move.quantity else 0.0
            location = move.location_dest_id if from_loss else move.location_id
            move.om_count_warehouse_id = location.warehouse_id if is_count else False

    def _om_count_case(self, table, value):
        return SQL(
            "(CASE WHEN %s AND %s = 'done' AND (%s = 'inventory') != (%s = 'inventory') THEN %s END)",
            table.is_inventory, table.state, table.location_id.usage, table.location_dest_id.usage, value,
        )

    def _compute_sql_om_count_accuracy(self, table):
        return self._om_count_case(table, SQL("CASE WHEN COALESCE(%s, 0) = 0 THEN 100.0 ELSE 0.0 END", table.quantity))

    def _compute_sql_om_count_warehouse_id(self, table):
        return self._om_count_case(table, SQL(
            "CASE WHEN %s = 'inventory' THEN %s ELSE %s END",
            table.location_id.usage, table.location_dest_id.warehouse_id, table.location_id.warehouse_id,
        ))
