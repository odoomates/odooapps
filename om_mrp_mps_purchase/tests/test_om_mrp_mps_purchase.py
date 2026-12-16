from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.om_mrp_mps.tests.common import MpsCommon


@tagged('post_install', '-at_install')
class TestMpsPurchase(MpsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Wood Vendor'})
        cls.table = cls.make_product('Table')
        cls.board = cls.make_product('Board')
        cls.price = cls.add_vendor(cls.board, delay=4)
        cls.make_bom(cls.table, [(cls.board, 2)], produce_delay=2)
        cls.plan_products(cls.table)

    @classmethod
    def add_vendor(cls, product, vendor=None, delay=0, **values):
        return cls.env['product.supplierinfo'].create({
            'partner_id': (vendor or cls.vendor).id, 'product_tmpl_id': product.product_tmpl_id.id, 'delay': delay,
            'price': 5, 'company_id': cls.company.id, **values})

    def purchase_lines(self, product=None):
        return self.env['purchase.order.line'].search(
            [('product_id', '=', (product or self.board).id)], order='date_planned, id')

    def request(self, product, quantity, day, **values):
        return self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'company_id': self.company.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_qty': quantity, 'date_planned': self.noon(day), **values})]})

    def test_requests_for_quotation_count(self):
        self.make_move(self.board, 20, 10)
        self.plan_products(self.board)
        order = self.request(self.board, 1, 8, uom_id=self.dozen.id)
        self.assertEqual(self.suggestions(self.board), [(10, 10, 8)])
        order.button_confirm()
        self.assertEqual(self.suggestions(self.board), [(10, 10, 8)], "once, as a receipt")
        order.button_cancel()
        self.assertEqual(self.suggestions(self.board), [(10, 10, 20)])

    def test_other_warehouse_and_vendor_returns_do_not_count(self):
        other = self.env['stock.warehouse'].create({'name': 'Other', 'code': 'OTH', 'company_id': self.company.id})
        self.make_move(self.board, 20, 10)
        self.plan_products(self.board)
        self.request(self.board, 12, 8).picking_type_id = other.in_type_id
        self.assertEqual(self.suggestions(self.board), [(10, 10, 20)])

    def test_orders_are_what_was_planned(self):
        self.make_move(self.table, 10, 12)
        self.make_move(self.table, 5, 15)
        self.assertEqual(self.suggestions(self.board), [(10, 10, 20), (13, 13, 10)])
        projected = {product: self.node(product).projected for product in (self.table, self.board)}
        result = self.order()
        self.assertEqual((len(result['created']), result['failed']), (4, []))
        lines = self.purchase_lines()
        self.assertEqual(
            [((line.date_planned.date() - self.today).days, line.product_qty) for line in lines], [(10, 20), (13, 10)],
            "each quantity keeps its date")
        self.assertEqual(len(lines.order_id), 1, "one request for the vendor")
        self.assertEqual(lines.order_id.state, 'draft')
        self.assertEqual((lines.order_id.date_order.date() - self.today).days, 6)
        self.assertEqual(self.lines(), [])
        self.assertEqual({product: self.node(product).projected for product in projected}, projected)
        lines.order_id.button_confirm()
        self.assertEqual(self.lines(), [])
        self.assertEqual({product: self.node(product).projected for product in projected}, projected)

    def test_vendor_confirms_a_later_date(self):
        """ Shown as short until then, but not ordered again. """
        self.make_move(self.table, 10, 12)
        self.order()
        line = self.purchase_lines()
        for confirm in (False, True):
            with self.subTest(confirm=confirm):
                if confirm:
                    line.order_id.button_confirm()
                    line.move_ids.date = self.noon(17)
                else:
                    line.date_planned = self.noon(17)
                node = self.node(self.board)
                self.assertEqual(self.suggestions(self.board), [])
                self.assertEqual(node.projected[11:19], [-20] * 7 + [0])

    def test_vendor_units_and_minimum(self):
        self.price.write({'uom_id': self.dozen.id, 'min_qty': 3})
        self.make_move(self.table, 10, 12)
        self.make_move(self.table, 25, 14)
        # at least 3 dozen; 50 needed two days later, 16 left
        self.assertEqual(self.suggestions(self.board), [(10, 10, 36), (12, 12, 36)])
        self.order()
        self.assertEqual(self.purchase_lines().mapped('product_qty'), [3, 3])
        self.assertEqual(self.purchase_lines().uom_id, self.dozen)
        self.assertEqual(self.lines(), [])

    def test_days_to_purchase(self):
        self.company.days_to_purchase = 3
        self.make_move(self.table, 10, 8)
        [order] = self.node(self.board).orders
        self.assertEqual((order['needed'], order['arrival'], order['order_by']), (6, 6, -1))

    def test_weekly_vendor(self):
        """ The vendor delivers on one day of the week: the last one before the need. """
        weekday = self.date(8).isoweekday()
        self.vendor.write({'group_rfq': 'week', 'group_on': str(weekday)})
        self.make_move(self.table, 10, 12)
        self.make_move(self.table, 10, 5)
        self.assertEqual(self.suggestions(self.board), [(3, 8, 20), (10, 8, 20)])
        self.order(self.board)
        self.assertEqual({line.date_planned.date() for line in self.purchase_lines()}, {self.date(8)})
        self.assertEqual(self.lines(self.board), [])

    def test_manual_reordering_rule_gives_vendor_and_route(self):
        other = self.env['res.partner'].create({'name': 'Second Vendor'})
        price = self.add_vendor(self.board, other, delay=7, sequence=50)
        self.env['stock.warehouse.orderpoint'].create({
            'product_id': self.board.id, 'location_id': self.stock.id, 'company_id': self.company.id,
            'trigger': 'manual', 'supplier_id': price.id})
        self.make_move(self.table, 10, 12)
        self.assertEqual(self.node(self.board).lead, 7)
        self.order(self.board)
        self.assertEqual(self.purchase_lines().order_id.partner_id, other)

    def test_no_vendor(self):
        self.price.unlink()
        self.make_move(self.table, 10, 12)
        self.assertTrue(self.node(self.board).problem)
        self.assertEqual(self.lines(self.board), [])

    def test_vendor_of_the_last_purchase(self):
        """ Without any vendor price, Odoo buys where the product was bought last. """
        self.price.unlink()
        order = self.request(self.board, 1, 6)
        order.button_confirm()
        order.picking_ids.action_cancel()
        order.order_line.date_planned = self.noon(6)
        self.make_move(self.table, 10, 12)
        node = self.node(self.board)
        self.assertEqual((node.kind, node.seller['partner_id'], node.lead), ('buy', self.vendor, 6))
        result = self.order(self.board)
        self.assertEqual((len(result['created']), result['failed']), (1, []))

    def test_vendor_stays_the_one_of_the_plan(self):
        """ The first vendor sells from 100 on, the second one any quantity but slower. """
        self.price.write({'min_qty': 100, 'sequence': 1})
        other = self.env['res.partner'].create({'name': 'Second Vendor'})
        self.add_vendor(self.board, other, delay=9, sequence=2)
        self.env['om.mps.item'].create({
            'product_id': self.board.id, 'warehouse_id': self.warehouse.id, 'min_qty': 1})
        self.make_move(self.table, 10, 12)
        self.assertEqual(self.node(self.board).source, 'Wood Vendor')
        self.order(self.board)
        self.assertEqual(self.purchase_lines().order_id.partner_id, self.vendor)

    def test_lines_of_the_plan_are_not_mixed(self):
        """ The needs of others and the lines of the plan do not change each other. """
        self.vendor.group_rfq = 'all'
        other = self.env['stock.rule'].Procurement(
            self.board, 7, self.unit, self.stock, 'Other', 'Other', self.company,
            {'warehouse_id': self.warehouse, 'date_planned': self.noon(20)})
        self.env['stock.rule'].run([other])
        self.make_move(self.table, 10, 12)
        self.order()
        self.assertEqual(self.purchase_lines().mapped('product_qty'), [20, 7])
        self.env['stock.rule'].run([other])
        self.assertEqual(self.purchase_lines().mapped('product_qty'), [20, 14])
        self.assertEqual(len(self.purchase_lines().order_id), 1)

    def test_subcontracting(self):
        """ The subcontractor gets the steel from the warehouse, 3 days before the delivery of the frames. """
        if not hasattr(self.env['mrp.bom'], '_bom_subcontract_find'):
            self.skipTest('needs mrp_subcontracting')
        self.warehouse.subcontracting_to_resupply = True
        frame, steel = self.make_product('Frame'), self.make_product('Steel')
        for product in (frame, steel):
            self.add_vendor(product, delay=1)
        bom = self.make_bom(frame, [(steel, 2)], type='subcontract', produce_delay=3)
        bom.subcontractor_ids = self.vendor
        self.plan_products(frame)
        self.make_move(frame, 10, 12)
        node = self.node(frame)
        self.assertEqual((node.kind, node.lead), ('subcontract', 3))
        self.assertEqual(self.suggestions(steel), [(9, 9, 20)])
        self.order(frame)
        self.assertEqual(self.suggestions(frame), [])
        self.assertEqual(self.suggestions(steel), [(9, 9, 20)], "needed for the request for quotation")
        detail = self.env['om.mps.plan'].with_user(self.worker).get_details(
            self.warehouse.id, steel.id, self.today_key(9), 'day')
        self.assertEqual(detail['demand'][0]['model'], 'purchase.order')
        self.purchase_lines(frame).order_id.button_confirm()
        self.assertEqual(self.suggestions(steel), [(9, 9, 20)], "needed for the transfer to the subcontractor")
        self.assertEqual(self.suggestions(frame), [])

    def test_subcontractor_with_its_own_components(self):
        if not hasattr(self.env['mrp.bom'], '_bom_subcontract_find'):
            self.skipTest('needs mrp_subcontracting')
        self.warehouse.subcontracting_to_resupply = False
        frame, steel = self.make_product('Frame'), self.make_product('Steel')
        self.add_vendor(frame)
        self.make_bom(frame, [(steel, 2)], type='subcontract').subcontractor_ids = self.vendor
        self.plan_products(frame)
        self.make_move(frame, 10, 12)
        self.assertTrue(self.node(frame).notes)
        self.assertNotIn((steel.id, self.warehouse.id), self.compute().nodes)

    def test_details(self):
        self.make_move(self.table, 10, 12)
        self.order()
        detail = self.env['om.mps.plan'].with_user(self.worker).get_details(
            self.warehouse.id, self.board.id, self.today_key(10), 'day')
        self.assertEqual([(line['model'], line['quantity']) for line in detail['supply']], [('purchase.order', 20)])
