from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL

KEEP_DAYS = 3


class OmPosBoardOrder(models.Model):
    """ Where an order is for its customer. It follows the dishes of the order on all kitchen screens. """
    _name = 'om.pos.board.order'
    _description = "Order on the Board"
    _order = 'id'

    order_id = fields.Many2one('pos.order', required=True, ondelete='cascade')
    config_id = fields.Many2one('pos.config', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='config_id.company_id', store=True)
    name = fields.Char(string="Order Number")
    preset_id = fields.Many2one('pos.preset', string="Service", ondelete='set null')
    preset_time = fields.Datetime(string="Wanted For")
    at_table = fields.Boolean()
    state = fields.Selection(
        [('preparing', "Preparing"), ('ready', "Ready"), ('collected', "Collected")],
        default='preparing', required=True)
    ready_date = fields.Datetime()
    collected_date = fields.Datetime()
    by_hand = fields.Boolean(string="Collected at the Counter")
    calls = fields.Integer(help="How many times the number was called.")
    version = fields.Integer(help="Technical: raised at every change of the kitchen.")

    _order_uniq = models.Constraint('UNIQUE(order_id)', "This order is already on the board.")

    @api.model
    def _lock_for(self, order):
        """ The record of an order, locked. Two kitchen screens can finish their dishes at the same moment: the
        second one is done again and sees what the first one did, so that the order becomes ready. """
        self.env.cr.execute(SQL(
            """ INSERT INTO om_pos_board_order (order_id, config_id, company_id, state, calls, version,
                                                create_date, write_date, create_uid, write_uid)
                     VALUES (%(order)s, %(config)s, %(company)s, 'preparing', 0, 0, now() AT TIME ZONE 'UTC',
                             now() AT TIME ZONE 'UTC', %(uid)s, %(uid)s)
                ON CONFLICT (order_id) DO UPDATE SET version = om_pos_board_order.version + 1
                  RETURNING id """,
            order=order.id, config=order.config_id.id, company=order.config_id.company_id.id, uid=self.env.uid),
            log_exceptions=False)
        record = self.browse(self.env.cr.fetchone()[0])
        record.invalidate_recordset()
        return record

    def _boards(self):
        return self.env['om.pos.order.board'].sudo().search([('config_ids', 'in', self.config_id.ids)])

    def _set_state(self, state, by_hand=False):
        now = fields.Datetime.now()
        for order in self:
            vals = {'state': state, 'by_hand': by_hand}
            if state == 'ready':
                vals.update(ready_date=now, collected_date=False, calls=order.calls + 1)
            elif state == 'collected':
                vals.update(collected_date=now)
            else:
                vals.update(ready_date=False, collected_date=False)
            order.write(vals)

    def _collect(self):
        for order in self.filtered(lambda order: order.state == 'ready'):
            # first here: the kitchen screens then follow, and find it collected
            order._set_state('collected', by_hand=True)
            self.env['om.pos.kitchen.ticket'].sudo().search(
                [('order_id', '=', order.order_id.id), ('is_open', '=', True)])._finish()
            order._boards()._notify_boards()

    def _restore(self):
        for order in self.filtered(lambda order: order.state == 'collected' and order.by_hand):
            # it was not called again: it only comes back where it was
            order.write({'state': 'ready', 'collected_date': False, 'by_hand': False})
            tickets = self.env['om.pos.kitchen.ticket'].sudo().search([('order_id', '=', order.order_id.id)])
            for ticket in tickets:
                stage = ticket.screen_id.stage_ids.filtered('is_ready')[:1]
                lines = ticket.line_ids.filtered(lambda line: line.done and line.quantity > 0)
                if stage and lines:
                    lines.write({
                        'stage_id': stage.id, 'stage_date': fields.Datetime.now(),
                        'done': stage == ticket.screen_id.stage_ids[-1:],
                    })
            tickets._kitchen_changed()
            order._boards()._notify_boards()

    def _call_again(self):
        for order in self.filtered(lambda order: order.state == 'ready'):
            # back on the customer screen when it had left it
            order.write({'calls': order.calls + 1, 'ready_date': fields.Datetime.now()})
            order._boards()._notify_boards()

    def _board_values(self, board):
        """ Read by anyone with the link of the screen: no name, no dish. """
        self.ensure_one()
        number = self.name or str(self.id)
        return {
            'id': self.id,
            'number': number,
            'service': self.preset_id.with_env(board.env).name or '' if board.show_service else '',
            'spoken': board.env._("Order %s, please collect", number),
            'calls': self.calls,
        }

    def _counter_values(self):
        self.ensure_one()
        return {
            'id': self.id,
            'number': self.name or str(self.id),
            'service': self.preset_id.name or '',
            'ready_date': fields.Datetime.to_string(self.ready_date) or False,
        }

    @api.autovacuum
    def _gc_orders(self):
        self.search([('create_date', '<', fields.Datetime.now() - timedelta(days=KEEP_DAYS))]).unlink()
