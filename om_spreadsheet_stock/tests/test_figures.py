from odoo import Command
from odoo.tests import tagged

from .common import NOW, WarehouseDashboardCase

INDIA = 'Asia/Kolkata'


@tagged('post_install', '-at_install')
class TestWarehouseFigures(WarehouseDashboardCase):

    # -- the open work ------------------------------------------------------------------

    def test_today_and_late(self):
        receipts, deliveries = self.warehouse.in_type_id, self.warehouse.out_type_id
        self.stock(100)
        self.transfer(receipts, scheduled=self.utc('2026-03-10 00:00:00'))
        self.transfer(receipts, scheduled=self.utc('2026-03-10 23:59:59'))
        self.transfer(receipts, scheduled=self.utc('2026-03-11 00:00:00'))      # tomorrow
        self.transfer(receipts, scheduled=self.utc('2026-03-09 23:59:59'))      # late
        self.transfer(deliveries, scheduled=self.utc('2026-03-10 08:00:00'))
        self.transfer(deliveries, scheduled=self.utc('2026-03-01 08:00:00'))    # late
        # put off after the deadline: late whatever the new date
        self.transfer(deliveries, scheduled=self.utc('2026-04-01 08:00:00'), deadline=self.utc('2026-03-05 08:00:00'))
        # no work: draft, cancelled and done
        self.transfer(deliveries, scheduled=self.utc('2026-03-10 08:00:00'), confirm=False)
        self.transfer(deliveries, scheduled=self.utc('2026-03-10 08:00:00')).action_cancel()
        self.validate(self.transfer(deliveries, scheduled=self.utc('2026-03-01 08:00:00')))

        self.assertEqual(self.figure('Transfers of Today', group='incoming'), 2)
        self.assertEqual(self.figure('Transfers of Today', group='outgoing'), 1)
        self.assertEqual(self.figure('Transfers of Today', group='internal'), 0)
        self.assertEqual(self.figure('Late Transfers', group='incoming'), 1)
        self.assertEqual(self.figure('Late Transfers', group='outgoing'), 2)
        self.assertEqual(self.figure('Late Transfers'), 3)

    def test_today_follows_the_time_zone_of_the_user(self):
        """ It is 01:30 of 11 March in India: the day runs from 18:30 UTC of the 10th to 18:30 UTC of the 11th """
        receipts = self.warehouse.in_type_id
        for moment in ('2026-03-10 18:29:59', '2026-03-10 18:30:00', '2026-03-11 18:29:59', '2026-03-11 18:30:00'):
            self.transfer(receipts, scheduled=self.utc(moment))
        self.assertEqual(self.figure('Transfers of Today', tz=INDIA), 2)
        self.assertEqual(self.figure('Late Transfers', tz=INDIA), 1)
        self.assertEqual(self.figure('Transfers of Today'), 2)
        self.assertEqual(self.figure('Late Transfers'), 0)

    def test_waiting_for_stock(self):
        deliveries = self.warehouse.out_type_id
        self.stock(8)
        self.assertEqual(self.transfer(deliveries, quantity=5).state, 'assigned')
        partly = self.transfer(deliveries, quantity=5)
        self.assertEqual(partly.state, 'assigned')
        nothing = self.transfer(deliveries, quantity=5)
        self.assertEqual(nothing.state, 'confirmed')
        self.transfer(self.warehouse.in_type_id)
        self.assertEqual(self.figure('Waiting for Stock'), 2)
        self.assertEqual(self.figure('Waiting for Stock', group='assigned'), 1)

    def test_backorders(self):
        receipts = self.warehouse.in_type_id
        kept = self.validate(self.transfer(receipts, quantity=5), quantity=2)
        self.assertEqual(kept.backorder_ids.state, 'assigned')
        self.validate(self.transfer(receipts, quantity=5), quantity=2, backorder=False)
        cancelled = self.validate(self.transfer(receipts, quantity=5), quantity=2)
        cancelled.backorder_ids.action_cancel()
        finished = self.validate(self.transfer(receipts, quantity=5), quantity=2)
        self.validate(finished.backorder_ids)
        self.assertEqual(self.figure('Open Backorders'), 1)
        self.assertEqual(self.figure('Open Backorders', group='assigned'), 1)
        # five transfers done, three of them left a backorder, whatever became of it
        self.assertEqual(self.figure('Transfers Done'), 5)
        self.assertEqual(self.figure('Transfers Done With a Backorder'), 3)

    def test_multi_step(self):
        """ Each step is a transfer of its own: the delivery that waits for its pick is to ship, not short """
        self.warehouse.delivery_steps = 'pick_ship'
        self.warehouse.reception_steps = 'two_steps'
        self.stock(10)
        self.env['stock.rule'].run([self.env['stock.rule'].Procurement(
            self.product, 5, self.product.uom_id, self.customer, 'SO', 'SO', self.company,
            {'warehouse_id': self.warehouse, 'date_planned': NOW, 'date_deadline': NOW},
        )])
        # Community creates the next step when a step is done: here the pick, then the delivery
        pickings = self.env['stock.picking'].search([('company_id', '=', self.company.id)])
        self.assertEqual(pickings.picking_type_id, self.warehouse.pick_type_id)
        self.assertEqual(self.figure('Transfers of Today', group='internal'), 1)
        self.validate(pickings)
        self.assertEqual(self.figure('Transfers of Today', group='internal'), 0)
        self.assertEqual(self.figure('Transfers of Today', group='outgoing'), 1)
        self.assertEqual(self.figure('Waiting for Stock'), 0)

        receipt = self.transfer(self.warehouse.in_type_id)
        self.validate(receipt)
        self.assertEqual(self.figure('Transfers of Today', group='internal'), 1, 'the products to put away')
        self.assertEqual(self.figure('Transfers Done'), 2)
        self.assertEqual(self.figure('Transfers Done', 'om_on_time'), 100)

    # -- the work done ------------------------------------------------------------------

    def test_on_time(self):
        receipts = self.warehouse.in_type_id
        day = self.utc('2026-03-05 10:00:00')
        early = self.validate(self.transfer(receipts, scheduled=day), done=self.utc('2026-03-04 10:00:00'))
        same_day = self.validate(self.transfer(receipts, scheduled=day), done=self.utc('2026-03-05 23:00:00'))
        late = self.validate(self.transfer(receipts, scheduled=day), done=self.utc('2026-03-06 01:00:00'))
        # the deadline counts, not the scheduled date
        promised = self.validate(
            self.transfer(receipts, scheduled=day, deadline=self.utc('2026-03-07 10:00:00')),
            done=self.utc('2026-03-06 10:00:00'))
        opened = self.transfer(receipts, scheduled=day)
        cancelled = self.transfer(receipts, scheduled=day)
        cancelled.action_cancel()

        pickings = early | same_day | late | promised | opened | cancelled
        self.assertEqual(pickings.mapped('om_on_time'), [100, 100, 0, 100, 0, 0])
        self.assertEqual(self.figure('Transfers Done'), 4)
        self.assertEqual(self.figure('Transfers Done Late'), 1)
        self.assertEqual(self.figure('Transfers Done', 'om_on_time'), 75)
        # 23:00 UTC is the next day in India, 01:00 is not the day after
        self.assertEqual(self.figure('Transfers Done', 'om_on_time', tz=INDIA), 50)
        self.assertEqual(pickings.with_context(tz=INDIA).mapped('om_on_time'), [100, 0, 0, 100, 0, 0])

    def test_on_time_after_a_change_of_the_scheduled_date(self):
        """ A transfer with a deadline put off or edited afterwards stays late """
        receipts = self.warehouse.in_type_id
        day, later = self.utc('2026-03-05 10:00:00'), self.utc('2026-03-20 10:00:00')
        put_off = self.transfer(receipts, scheduled=day, deadline=day)
        put_off.scheduled_date = later
        self.validate(put_off, done=self.utc('2026-03-08 10:00:00'))
        edited = self.validate(
            self.transfer(receipts, scheduled=day, deadline=day), done=self.utc('2026-03-08 10:00:00'))
        edited.is_locked = False
        edited.scheduled_date = later
        self.assertEqual(edited.scheduled_date, later)
        self.assertEqual(self.figure('Transfers Done', 'om_on_time'), 0)
        self.assertEqual(self.figure('Transfers Done Late'), 2)

    def test_throughput(self):
        receipts, deliveries = self.warehouse.in_type_id, self.warehouse.out_type_id
        receipt = self.validate(self.transfer(receipts, quantity=10, move_ids=[
            Command.create({
                'product_id': product.id, 'product_uom_qty': 10, 'uom_id': product.uom_id.id,
                'location_id': self.supplier.id, 'location_dest_id': self.warehouse.lot_stock_id.id,
            }) for product in self.products
        ]))
        delivery = self.validate(self.transfer(deliveries, quantity=4))
        back = delivery._create_return()
        back.move_ids.product_uom_qty = 1
        back.action_confirm()
        self.validate(back)
        cancelled = self.transfer(deliveries, quantity=1)
        cancelled.action_cancel()
        cancelled.date_done = NOW
        # the date of a cancelled transfer does not make it a done one
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(self.figure('Transfers Done'), 3)
        self.assertEqual(self.figure('Lines Done'), 5)
        period = (self.utc('2026-03-11 00:00:00'), self.utc('2026-03-12 00:00:00'))
        self.assertEqual(self.figure('Transfers Done', filters={'Period': period}), 0)
        self.assertEqual(self.figure('Lines Done', filters={'Period': period}), 0)

    def test_done_by_is_the_user_who_validated(self):
        receipts = self.warehouse.in_type_id
        validated = self.validate(self.transfer(receipts, user_id=self.env.user.id), user=self.worker)
        self.assertEqual(validated.user_id, self.env.user)
        self.assertEqual(validated.om_done_by_id, self.worker)
        # validated without a message: the responsible
        silent = self.transfer(receipts, user_id=self.worker.id).with_context(tracking_disable=True)
        self.validate(silent)
        opened = self.transfer(receipts, user_id=self.worker.id)
        self.assertFalse(opened.om_done_by_id)
        # editing the transfer afterwards changes nothing
        validated.note = 'Checked by the office'
        self.env.flush_all()
        self.assertEqual(
            self.env['stock.picking']._read_group(
                [('company_id', '=', self.company.id), ('state', '=', 'done')], ['om_done_by_id'], ['__count']),
            [(self.worker, 2)])

    # -- counts and stock ---------------------------------------------------------------

    def test_count_accuracy(self):
        shelf = self.env['stock.location'].create({
            'name': 'Shelf', 'location_id': self.warehouse.lot_stock_id.id, 'company_id': self.company.id})
        for product in self.products:
            self.stock(10, product=product)
        self.stock(10, self.second.lot_stock_id)
        self.count(10)                                          # right
        self.count(8, product=self.products[1])                 # less than recorded
        self.count(12, product=self.products[2])                # more than recorded
        self.count(10, self.second.lot_stock_id)                # right, in the second warehouse
        # not counts: a relocation, a scrap and a receipt
        self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', self.warehouse.lot_stock_id.id),
        ]).move_quants(location_dest_id=shelf)
        self.env['stock.move'].create({
            'product_id': self.product.id, 'product_uom_qty': 1, 'quantity': 1, 'uom_id': self.product.uom_id.id,
            'is_scrap': True, 'picked': True, 'company_id': self.company.id, 'location_id': shelf.id,
            'location_dest_id': self.company.scrap_location_id.id,
        })._action_done()
        self.validate(self.transfer(self.warehouse.in_type_id))

        self.assertEqual(self.figure('Counts'), 4)
        self.assertEqual(self.figure('Counts With a Difference'), 2)
        self.assertEqual(self.figure('Counts', 'om_count_accuracy'), 50)
        first, second = {'Warehouse': self.warehouse.ids}, {'Warehouse': self.second.ids}
        self.assertEqual(self.figure('Counts', filters=first), 3)
        self.assertEqual(self.figure('Counts With a Difference', filters=first), 2)
        self.assertEqual(self.figure('Counts', filters=second), 1)
        self.assertEqual(self.figure('Counts', 'om_count_accuracy', filters=second), 100)
        moves = self.env['stock.move'].search([('company_id', '=', self.company.id), ('is_inventory', '=', True)])
        self.assertEqual(sorted(moves.mapped('om_count_accuracy')), [0, 0, 0, 100, 100])
        # the relocation is in no average, in the analysis of the moves either
        self.assertEqual(moves._read_group([('id', 'in', moves.ids)], [], ['om_count_accuracy:avg']), [(50.0,)])
        self.assertEqual(moves.om_count_warehouse_id, self.warehouse | self.second)

    def test_stock(self):
        self.stock(-3)
        self.stock(-2, self.second.lot_stock_id)
        self.stock(-1, product=self.products[1])
        self.stock(7, product=self.products[2])
        self.stock(-9, self.other.lot_stock_id)
        self.stock(-9, self.warehouse.company_id.internal_transit_location_id)
        self.assertEqual(self.figure('Negative Stock'), 3)
        self.assertEqual(self.figure('Negative Stock', 'product_id:count_distinct'), 2)
        self.assertEqual(self.figure('Negative Stock', filters={'Warehouse': self.second.ids}), 1)
        self.assertEqual(
            self.figure('Stock by Location', 'quantity:sum', group=self.warehouse.lot_stock_id.with_user(self.worker)),
            7)

    def test_expiring_lots(self):
        if 'expiration_date' not in self.env['stock.quant']._fields:
            self.skipTest('The lots have no expiration date without the expiration dates of Inventory')
        self.product.write({'tracking': 'lot', 'use_expiration_date': True})
        for index, (expiration, quantity) in enumerate((
            ('2026-03-10 10:00:00', 5), ('2026-03-20 10:00:00', 5), ('2026-04-09 19:00:00', 5),
            ('2026-04-09 21:00:00', 5), ('2026-03-20 10:00:00', 0),
        )):
            lot = self.env['stock.lot'].create({
                'name': f'DASH{index}', 'product_id': self.product.id, 'company_id': self.company.id})
            lot.expiration_date = expiration
            if quantity:
                self.stock(quantity, lot=lot)
                # the same lot on a second place is one lot
                self.stock(quantity, self.second.lot_stock_id, lot=lot)
        self.assertEqual(self.figure('Lots Expiring in 30 Days', 'lot_id:count_distinct'), 3)
        self.assertEqual(self.figure('Expired Lots', 'lot_id:count_distinct'), 1)

    # -- filters and companies ----------------------------------------------------------

    def test_filters_and_companies(self):
        for operation, count in (
            (self.warehouse.in_type_id, 1), (self.warehouse.out_type_id, 2), (self.second.in_type_id, 3),
            (self.other.in_type_id, 4),
        ):
            for _index in range(count):
                self.transfer(operation)
                self.validate(self.transfer(operation))
        both = self.company | self.other_company
        for name in ('Transfers of Today', 'Transfers Done', 'Lines Done'):
            with self.subTest(figure=name):
                self.assertEqual(self.figure(name), 6)
                self.assertEqual(self.figure(name, companies=both), 10)
                self.assertEqual(self.figure(name, filters={'Warehouse': self.warehouse.ids}), 3)
                self.assertEqual(self.figure(name, filters={'Operation Type': self.second.in_type_id.ids}), 3)
                self.assertEqual(self.figure(name, filters={
                    'Warehouse': self.warehouse.ids, 'Operation Type': self.warehouse.out_type_id.ids}), 2)
        self.worker.company_ids = self.company
        self.assertEqual(self.figure('Transfers Done'), 6)
        self.assertFalse(self.env['stock.picking'].with_user(self.worker).search(
            [('company_id', '=', self.other_company.id)]))

    def test_sql_and_records_agree(self):
        """ The figures are computed in SQL, the fields of a record in Python: both follow one definition """
        receipts = self.warehouse.in_type_id
        for scheduled, deadline, done in (
            ('2026-03-01 18:00:00', False, '2026-03-01 19:00:00'),
            ('2026-03-01 18:00:00', '2026-03-01 18:45:00', '2026-03-02 18:20:00'),
            ('2026-03-05 18:00:00', '2026-03-01 18:00:00', '2026-03-02 18:00:00'),
            ('2026-03-01 23:59:59', False, '2026-03-02 00:00:00'),
        ):
            self.validate(
                self.transfer(receipts, scheduled=self.utc(scheduled), deadline=deadline and self.utc(deadline)),
                done=self.utc(done))
        Picking = self.env['stock.picking']
        for tz in ('UTC', INDIA, 'America/Los_Angeles', 'Pacific/Auckland'):
            pickings = Picking.with_context(tz=tz).search([('company_id', '=', self.company.id)])
            with self.subTest(tz=tz):
                for picking in pickings:
                    self.assertEqual(
                        Picking.with_context(tz=tz)._read_group([('id', '=', picking.id)], [], ['om_on_time:avg']),
                        [(picking.om_on_time,)])
