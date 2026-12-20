from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestOmStockDesk(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.group_user').implied_ids += (
            cls.env.ref('stock.group_stock_multi_locations') + cls.env.ref('stock.group_production_lot'))
        cls.company = cls.env['res.company'].create({'name': 'OMD Company'})
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls.user = new_test_user(
            cls.env, 'omd_user', groups='stock.group_stock_user', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.desk = cls.env['om.stock.barcode'].with_user(cls.user)
        warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.stock = warehouse.lot_stock_id
        cls.internal, cls.incoming, cls.outgoing = warehouse.int_type_id, warehouse.in_type_id, warehouse.out_type_id
        cls.shelf_a, cls.shelf_b = cls.env['stock.location'].create([
            {'name': name, 'barcode': f'OMD-{name}', 'location_id': cls.stock.id} for name in ('A', 'B')])
        cls.box, cls.milk, cls.scanner = cls.env['product.product'].create([
            {'name': f'OMD {name}', 'barcode': f'OMD{name}', 'is_storable': True, 'tracking': tracking}
            for name, tracking in (('Box', 'none'), ('Milk', 'lot'), ('Scanner', 'serial'))])
        cls.lots = cls.env['stock.lot'].create([
            {'name': name, 'product_id': cls.milk.id} for name in ('OMD-L1', 'OMD-L2')])
        cls._put(cls.box, cls.shelf_a, 10)
        for lot in cls.lots:
            cls._put(cls.milk, cls.shelf_a, 5, lot)

    @classmethod
    def _put(cls, product, location, quantity, lot=None):
        cls.env['stock.quant']._update_available_quantity(product, location, quantity, lot_id=lot)

    def _on_hand(self, product, location, lot=None):
        quants = self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', '=', location.id)])
        return sum(quants.filtered(lambda quant: not lot or quant.lot_id == lot).mapped('quantity'))

    def _transfer(self, *lines, operation=None, source=None, dest=None, shortage='ask'):
        return self.desk.desk_transfer({
            'picking_type_id': (operation or self.internal).id,
            'location_id': (source or self.shelf_a).id,
            'location_dest_id': (dest or self.shelf_b).id,
            'lines': [{'product_id': product.id, 'qty': qty, 'lot_name': lot} for product, qty, lot in lines],
        }, shortage)

    def _delivery(self, qty, product=None, operation=None, origin=False):
        product, operation = product or self.box, operation or self.outgoing
        picking = self.env['stock.picking'].create({
            'picking_type_id': operation.id,
            'origin': origin,
            'move_ids': [Command.create({
                'name': product.name, 'product_id': product.id, 'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': operation.default_location_src_id.id,
                'location_dest_id': operation.default_location_dest_id.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        return picking

    # ------------------------------------------------------------------
    # Grid
    # ------------------------------------------------------------------

    def test_figures_are_those_of_the_location(self):
        self._delivery(4)
        self._put(self.box, self.shelf_b, 3)

        def figures(location):
            row = self.desk.desk_products('OMDBox', False, location.id)['products'][0]
            return row['on_hand'], row['reserved'], row['free']

        self.assertEqual(figures(self.shelf_a), (10, 4, 6))
        self.assertEqual(figures(self.shelf_b), (3, 0, 3))
        self.assertEqual(figures(self.stock), (13, 4, 9))
        details = self.desk.desk_stock(self.box.id)
        self.assertEqual([row['free'] for row in details['quants']], [6, 3])
        self.assertEqual([row['quantity'] for row in details['holders']], [4])

    def test_in_stock_filter(self):
        def found(location, in_stock):
            rows = self.desk.desk_products('OMD ', False, location.id, in_stock)['products']
            return {row['id'] for row in rows} & set((self.box + self.milk + self.scanner).ids)
        self.assertEqual(found(self.shelf_a, False), {self.box.id, self.milk.id, self.scanner.id})
        self.assertEqual(found(self.shelf_a, True), {self.box.id, self.milk.id})
        self.assertFalse(found(self.shelf_b, True))

    def test_scans(self):
        self.assertEqual(self.desk.desk_scan('OMDBox')['product']['id'], self.box.id)
        lot = self.desk.desk_scan('OMD-L1')
        self.assertEqual((lot['product']['id'], lot['lot_name']), (self.milk.id, 'OMD-L1'))
        self.assertEqual(self.desk.desk_scan('OMD-A')['location']['id'], self.shelf_a.id)
        self.assertEqual(self.desk.desk_scan('OMD-NOPE')['type'], 'error')

    # ------------------------------------------------------------------
    # Quick transfer
    # ------------------------------------------------------------------

    def test_internal_transfer(self):
        result = self._transfer((self.box, 4, ''), (self.milk, 3, 'OMD-L2'), (self.milk, 1, ''))
        self.assertTrue(result['done'])
        self.assertEqual((self._on_hand(self.box, self.shelf_a), self._on_hand(self.box, self.shelf_b)), (6, 4))
        self.assertEqual(self._on_hand(self.milk, self.shelf_b), 4)
        self.assertGreaterEqual(self._on_hand(self.milk, self.shelf_b, self.lots[1]), 3)
        self.assertEqual(self.env['stock.picking'].browse(result['picking_id']).user_id, self.user)

    def test_missing_stock_asks_first(self):
        self._delivery(4)
        pickings = self.env['stock.picking'].search_count([])
        missing = self._transfer((self.box, 5, ''), (self.box, 3, ''))['missing']
        self.assertEqual([(row['asked'], row['on_hand'], row['free']) for row in missing], [(3, 10, 1)])
        self.assertEqual(self.env['stock.picking'].search_count([]), pickings, "Asking leaves nothing behind.")
        self._transfer((self.box, 5, ''), (self.box, 3, ''), shortage='available')
        self.assertEqual((self._on_hand(self.box, self.shelf_a), self._on_hand(self.box, self.shelf_b)), (4, 6))

    def test_move_everything(self):
        self._delivery(8)
        self.assertIn('missing', self._transfer((self.box, 5, '')))
        self.assertTrue(self._transfer((self.box, 5, ''), shortage='all')['done'])
        self.assertEqual((self._on_hand(self.box, self.shelf_a), self._on_hand(self.box, self.shelf_b)), (5, 5))

    def test_receipt_of_serial_numbers(self):
        def receive(*names):
            return self._transfer(*[(self.scanner, 1, name) for name in names], operation=self.incoming)
        self.assertEqual(receive('OMD-S1', 'OMD-S1')['type'], 'error')
        self.assertEqual(receive('')['type'], 'error')
        self.assertFalse(self._on_hand(self.scanner, self.shelf_b))
        self.assertTrue(receive('OMD-S1', 'OMD-S2')['done'])
        self.assertEqual(self._on_hand(self.scanner, self.shelf_b), 2)

    def test_refused_transfers(self):
        self.assertEqual(self._transfer((self.box, 1, ''), dest=self.shelf_a)['type'], 'error')
        self.assertEqual(self._transfer((self.box, 0, ''))['type'], 'error')
        self.assertEqual(self._transfer((self.milk, 1, 'OMD-NOPE'))['type'], 'error')
        self.assertEqual(self._transfer()['type'], 'error')
        reader = new_test_user(self.env, 'omd_reader', groups='base.group_user', company_id=self.company.id,
                               company_ids=[Command.set(self.company.ids)])
        with self.assertRaises(AccessError):
            self.desk.with_user(reader).desk_open()

    def _order(self, picking, *lines, shortage='ask', extra='ask', backorder='ask'):
        return self.desk.desk_transfer({
            'picking_id': picking.id,
            'lines': [{'product_id': product.id, 'qty': qty, 'lot_name': lot} for product, qty, lot in lines],
        }, shortage, extra, backorder)

    def test_receipt_of_an_order(self):
        receipt = self._delivery(10, operation=self.incoming, origin='OMD-PO1')
        rows = self.desk.desk_orders(self.incoming.id, 'OMD-PO1')
        self.assertEqual([(row['id'], row['origin'], row['started']) for row in rows], [(receipt.id, 'OMD-PO1', False)])
        self.assertEqual(self.desk.desk_scan('OMD-PO1')['id'], receipt.id)
        self.assertEqual(self.desk.desk_order(receipt.id)['lines'][0]['expected'], 10)
        pickings = self.env['stock.picking'].search_count([])
        self.assertEqual(self._order(receipt, (self.box, 6, ''))['backorder'][0]['done'], 6)
        self.assertEqual(self._order(receipt, (self.box, 6, ''), (self.milk, 1, 'OMD-L1'))['extra'][0]['expected'], 0)
        self.assertEqual((receipt.state, receipt.move_ids.picked, self.env['stock.picking'].search_count([])),
                         ('assigned', False, pickings), "Asking leaves nothing behind.")
        self.assertTrue(self._order(receipt, (self.box, 6, ''), backorder='yes')['done'])
        self.assertEqual((receipt.move_ids.quantity, receipt.backorder_ids.move_ids.product_uom_qty), (6, 4))
        self.assertEqual(receipt.backorder_ids.origin, 'OMD-PO1')
        self.assertEqual(self._on_hand(self.box, self.stock), 6)
        receipt.backorder_ids.move_line_ids.om_barcode_qty = 1
        self.assertTrue(self.desk.desk_orders(self.incoming.id, 'OMD-PO1')[0]['started'])
        self.assertEqual(self._order(receipt.backorder_ids, (self.box, 4, ''))['type'], 'error')

    def test_delivery_of_an_order(self):
        delivery = self._delivery(6, origin='OMD-SO1')
        self._delivery(4)
        self.assertEqual(self._order(delivery, (self.box, 7, ''), extra='add')['missing'][0]['free'], 6,
                         "What the delivery holds counts as free.")
        result = self._order(delivery, (self.box, 7, ''), shortage='available', extra='add', backorder='no')
        self.assertTrue(result['done'])
        self.assertEqual((delivery.move_ids.quantity, delivery.backorder_ids), (6, self.env['stock.picking']))
        lots = self._delivery(3, product=self.milk, origin='OMD-SO2')
        self.assertTrue(self._order(lots, (self.milk, 3, 'OMD-L2'), backorder='no')['done'])
        self.assertEqual(lots.move_line_ids.lot_id, self.lots[1])

    # ------------------------------------------------------------------
    # Ready transfers
    # ------------------------------------------------------------------

    def test_validate_ready_transfers(self):
        ready, started, short = self._delivery(2), self._delivery(3), self._delivery(20)
        started.move_line_ids.om_barcode_qty = 1
        rows = {row['id']: (row['started'], row['short']) for row in self.desk.desk_ready(self.outgoing.id)}
        self.assertEqual((rows[ready.id], rows[started.id]), ((False, False), (True, False)))
        self.assertEqual(self.desk.desk_validate(ready.id)['result'], 'done')
        self.assertEqual(self.desk.desk_validate(ready.id)['result'], 'error', "It is done already.")
        self.assertEqual(self.desk.desk_validate(started.id)['result'], 'attention')
        self.assertNotEqual(self.desk.desk_validate(short.id)['result'], 'done')
        self.assertEqual((ready.state, started.move_line_ids.om_barcode_qty), ('done', 1))
        self.assertFalse((started + short).filtered(lambda picking: picking.state == 'done'))

    def test_question_undoes_the_validation(self):
        picking = self._delivery(2)

        def ask(pickings):
            pickings.note = 'Half done'
            return {'type': 'ir.actions.act_window', 'res_model': 'stock.picking'}
        with patch.object(self.env.registry['stock.picking'], 'button_validate', ask):
            self.assertEqual(self.desk.desk_validate(picking.id)['result'], 'attention')
        self.assertEqual((picking.state, picking.note), ('assigned', False))

    def test_failure_undoes_the_validation(self):
        picking = self._delivery(2)

        def fail(pickings):
            pickings.note = 'Half done'
            raise UserError(picking.name)
        with patch.object(self.env.registry['stock.picking'], 'button_validate', fail):
            self.assertEqual(self.desk.desk_validate(picking.id)['result'], 'error')
        self.assertEqual((picking.state, picking.note), ('assigned', False))

    # ------------------------------------------------------------------
    # Today
    # ------------------------------------------------------------------

    def test_today_in_the_time_zone_of_the_user(self):
        self.user.tz = 'Asia/Tokyo'
        self._transfer((self.box, 1, ''))
        self._transfer((self.box, 1, ''))
        today, old = (row['id'] for row in self.desk.desk_today()['pickings'])
        now = fields.Datetime.now()
        local = fields.Datetime.context_timestamp(self.desk, now)
        midnight = now - timedelta(hours=local.hour, minutes=local.minute, seconds=local.second)
        self.env['stock.picking'].browse(today).date_done = midnight
        self.env['stock.picking'].browse(old).date_done = midnight - timedelta(seconds=1)
        result = self.desk.desk_today()
        self.assertEqual([row['id'] for row in result['pickings']], [today])
        self.assertEqual(result['totals'], [{'code': 'internal', 'count': 1}])
        self.env['stock.picking'].browse(today).user_id = self.env.user
        self.env.flush_all()
        self.assertFalse(self.desk.desk_today(mine=True)['pickings'])

    def test_today_shows_who_validated(self):
        picking = self._delivery(2)
        self.assertNotEqual(picking.user_id, self.user)
        self.desk.desk_validate(picking.id)
        self.assertEqual([(row['id'], row['user']) for row in self.desk.desk_today(mine=True)['pickings']],
                         [(picking.id, self.user.name)])
