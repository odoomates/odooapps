from odoo import models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _om_board_sync(self):
        """ Put the orders where their dishes are on the kitchen screens: an order is ready when the last screen
        has finished its part. """
        Order = self.env['om.pos.board.order'].sudo()
        for order in self.sudo().exists():
            lines = self.env['om.pos.kitchen.line'].sudo().search(
                [('ticket_id.order_id', '=', order.id), ('quantity', '>', 0)])
            record = Order._lock_for(order)
            if not lines or order.state == 'cancel':
                record._boards()._notify_boards()
                record.unlink()
                continue
            record.write({
                'name': order.tracking_number or order.pos_reference,
                'preset_id': order.preset_id.id,
                'preset_time': order.preset_time,
                'at_table': order._om_board_at_table(),
            })
            states = {line._om_board_state() for line in lines}
            if 'preparing' in states:
                state = 'preparing'
            elif states == {'collected'}:
                state = 'collected'
            else:
                state = 'ready'
            if record.state == 'collected' and all(line.done for line in lines):
                state = 'collected'
            if state != record.state:
                record._set_state(state)
            record._boards()._notify_boards()

    def _om_board_at_table(self):
        self.ensure_one()
        return bool('table_id' in self._fields and self.table_id)
