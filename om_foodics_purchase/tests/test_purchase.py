import copy
from datetime import datetime

from odoo.tests import tagged

from odoo.addons.om_foodics.tests.common import mock_foodics, page
from odoo.addons.om_foodics_stock.tests.common import FoodicsStockCommon, _transaction

SUPPLIERS = [
    {'id': 'sp-1', 'name': 'Fresh Farms', 'contact_name': 'Jamal', 'phone': '0551112222', 'code': 'S01',
     'email': 'sales@freshfarms.example', 'deleted_at': None,
     'items': [{'id': 'ii-chicken', 'pivot': {'order_unit': 'Box', 'order_to_storage_factor': 5,
                                              'minimum_order_quantity': 2, 'cost': 90, 'code': 'FF-CHK'}}]},
    # a vendor of Odoo, found by its e-mail
    {'id': 'sp-2', 'name': 'The Bakery', 'contact_name': None, 'phone': None, 'code': 'S02',
     'email': 'orders@bakery.example', 'deleted_at': None,
     'items': [{'id': 'ii-bread', 'pivot': {'order_unit': 'Piece', 'order_to_storage_factor': 1,
                                            'minimum_order_quantity': None, 'cost': 0.4, 'code': None}}]},
]


def _item(item, quantity, cost, received, factor=1, unit='Piece'):
    return {'id': item, 'pivot': {'quantity': quantity, 'cost': cost, 'unit': unit, 'unit_to_storage_factor': factor,
                                  'quantity_received': received}}


def _po(pid, status, items, supplier='sp-1', **extra):
    return {'id': pid, 'reference': pid.upper(), 'status': status, 'business_date': '2026-12-02',
            'delivery_date': '2026-12-03', 'additional_cost': extra.pop('additional_cost', 0), 'notes': None,
            'supplier': {'id': supplier, 'name': next(s['name'] for s in SUPPLIERS if s['id'] == supplier)},
            'branch': {'id': 'br-1', 'name': 'Olaya'}, 'items': items, 'closed_at': extra.pop('closed_at', None),
            'updated_at': extra.pop('updated_at', '2026-12-03 10:00:00'), **extra}


PURCHASE_ORDERS = [
    # 2 boxes of 5 kg at 90 a box, and 100 breads: 80 came, then closed
    _po('po-1', 6, [_item('ii-chicken', 2, 90, 2, factor=5, unit='Box'), _item('ii-bread', 100, 0.5, 80)],
        closed_at='2026-12-03 08:30:00'),
    _po('po-2', 3, [_item('ii-chicken', 1, 90, 0, factor=5, unit='Box')]),
    _po('po-3', 1, [_item('ii-bread', 10, 0.5, 0)]),
    _po('po-4', 5, [_item('ii-bread', 50, 0.4, 20)], supplier='sp-2'),
    _po('po-5', 2, [_item('ii-bread', 30, 0.4, 0)], supplier='sp-2'),
    _po('po-6', 4, [_item('ii-bread', 30, 0.4, 0)], supplier='sp-2'),
]


@tagged('post_install', '-at_install')
class TestFoodicsPurchase(FoodicsStockCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bakery = cls.env['res.partner'].create({'name': 'Bakery of Odoo', 'email': 'orders@bakery.example'})
        if 'import_recipes' in cls.backend._fields:
            cls.backend.import_recipes = False

    @classmethod
    def routes(cls, orders=None, **kwargs):
        routes = super().routes(**kwargs)
        routes['GET suppliers'] = page(SUPPLIERS)
        routes['GET purchase_orders'] = page(PURCHASE_ORDERS if orders is None else orders)
        return routes

    def import_purchases(self, payload=None, orders=None):
        with mock_foodics(self.routes(orders=orders)) as fake:
            self.backend._fdk_import_purchases(
                payload if payload is not None else {'date_from': '2026-12-01', 'date_to': '2026-12-03'})
        return fake

    def order(self, external_id):
        return self.env['om.foodics.purchase']._fdk_record(self.backend, external_id)

    def test_suppliers(self):
        self.import_inventory()
        farms = self.env['om.foodics.supplier']._fdk_record(self.backend, 'sp-1')
        self.assertEqual((farms.name, farms.ref, farms.supplier_rank, farms.is_company),
                         ('Fresh Farms', 'S01', 1, True))
        self.assertEqual(farms.child_ids.name, 'Jamal')
        chicken = self.item('ii-chicken')
        price = self.env['product.supplierinfo'].search([('partner_id', '=', farms.id)])
        self.assertEqual((price.product_id, price.price, price.min_qty, price.product_code),
                         (chicken, 18, 10, 'FF-CHK'), "per kg: a box is 5 kg")
        self.assertEqual(self.env['om.foodics.supplier']._fdk_record(self.backend, 'sp-2'), self.bakery)
        self.assertEqual(self.bakery.name, 'Bakery of Odoo', "a contact of Odoo is not changed")
        partners = self.env['res.partner'].search_count([])
        prices = self.env['product.supplierinfo'].search_count([])
        self.import_inventory()
        self.assertEqual(self.env['res.partner'].search_count([]), partners)
        self.assertEqual(self.env['product.supplierinfo'].search_count([]), prices)

    def test_purchase_orders(self):
        self.import_purchases()
        chicken, bread = self.item('ii-chicken'), self.item('ii-bread')
        po1 = self.order('po-1')
        self.assertEqual(po1.state, 'purchase')
        self.assertEqual(po1.origin, 'Foodics PO-1')
        lines = {line.product_id: line for line in po1.order_line}
        self.assertEqual((lines[chicken].product_qty, lines[chicken].price_unit, lines[chicken].qty_received),
                         (10, 18, 10))
        self.assertEqual((lines[bread].product_qty, lines[bread].qty_received), (100, 80))
        self.assertFalse(po1.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')),
                         "closed in Foodics: the rest is cancelled")
        receipt = po1.picking_ids.filtered(lambda p: p.state == 'done')
        self.assertEqual(receipt.date_done, datetime(2026, 12, 3, 8, 30))
        self.assertEqual(set(receipt.move_ids.mapped('date')), {datetime(2026, 12, 3, 8, 30)})
        self.assertEqual(self.qty(chicken, self.location('br-1')), 10)
        self.assertEqual((self.order('po-2').state, self.order('po-2').order_line.qty_received), ('purchase', 0))
        self.assertFalse(self.order('po-3'), "a draft of Foodics")
        self.assertFalse(self.order('po-6'), "declined in Foodics")
        self.assertEqual(self.order('po-5').state, 'draft', "pending in Foodics: a request for quotation")
        po4 = self.order('po-4')
        self.assertEqual(po4.partner_id, self.bakery)
        self.assertEqual(po4.order_line.qty_received, 20)
        self.assertTrue(po4.picking_ids.filtered(lambda p: p.state == 'assigned'), "30 still to come")
        # again: nothing made nor received twice
        orders = self.env['purchase.order'].search_count([])
        self.import_purchases()
        self.assertEqual(self.env['purchase.order'].search_count([]), orders)
        self.assertEqual(po4.order_line.qty_received, 20)
        self.assertEqual(lines[bread].qty_received, 80)
        # the rest of po-4 comes in Foodics
        orders_data = copy.deepcopy(PURCHASE_ORDERS)
        orders_data[3].update(status=6, closed_at='2026-12-04 09:00:00')
        orders_data[3]['items'][0]['pivot']['quantity_received'] = 50
        self.import_purchases(orders=orders_data)
        self.assertEqual(po4.order_line.qty_received, 50)
        self.assertEqual(self.qty(bread, self.location('br-1')), 80 + 50)

    def test_switch_open_orders(self):
        self.backend.mode = 'switch'
        self.backend.action_switch_purchases()
        self.import_purchases(payload={'switch': True})
        imported = self.env['om.foodics.purchase'].search([('backend_id', '=', self.backend.id)])
        self.assertEqual(sorted(imported.mapped('external_id')), ['po-2', 'po-4', 'po-5'])
        self.backend.purchase_from = '2026-12-01'
        self.import_purchases(payload={'switch': True})
        imported = self.env['om.foodics.purchase'].search([('backend_id', '=', self.backend.id)])
        self.assertEqual(sorted(imported.mapped('external_id')), ['po-1', 'po-2', 'po-4', 'po-5'])

    def test_direct_purchase(self):
        """ A purchase without a purchase order becomes a received purchase order; the receipt of a
        purchase order is not moved twice. """
        self.import_purchases()
        bread = self.item('ii-bread')
        branch = self.location('br-1')
        before = self.qty(bread, branch)
        transactions = [
            _transaction('t-buy', 1, 'br-1', [('ii-bread', 40)], supplier={'id': 'sp-2'},
                         invoice_number='INV-77', posted='2026-12-02 15:00:00'),
            _transaction('t-po1', 1, 'br-1', [('ii-bread', 80)], purchase_order={'id': 'po-1'}),
        ]
        transactions[0]['items'][0]['pivot']['cost'] = 20
        self.import_stock(transactions=transactions, counts=[])
        self.assertEqual(self.qty(bread, branch), before + 40)
        direct = self.env['om.foodics.purchase'].search([('external_id', '=', 'purchasing:t-buy')])
        order = direct.record_id
        self.assertTrue(direct.direct)
        self.assertEqual((order.partner_id, order.partner_ref, order.state), (self.bakery, 'INV-77', 'purchase'))
        self.assertEqual((order.order_line.product_qty, order.order_line.price_unit, order.order_line.qty_received),
                         (40, 0.5, 40))
        links = self.env['om.foodics.stock.transaction'].search([('backend_id', '=', self.backend.id)])
        self.assertEqual(links.filtered(lambda t: t.external_id == 't-buy').move_ids.purchase_line_id,
                         order.order_line)
        po1 = links.filtered(lambda t: t.external_id == 't-po1')
        self.assertFalse(po1.move_ids)
        self.assertIn(self.order('po-1').name, po1.note)
        self.import_stock(transactions=transactions, counts=[])
        self.assertEqual(self.qty(bread, branch), before + 40, "once")

    def test_total_mismatch(self):
        orders = [_po('po-9', 3, [_item('ii-bread', 10, 0.5, 0)], additional_cost=15)]
        self.import_purchases(orders=orders)
        Mismatch = self.env['om.connector.mismatch']
        domain = [('backend_model', '=', 'om.foodics.backend'), ('backend_id', '=', self.backend.id),
                  ('kind', '=', 'total')]
        self.assertEqual(Mismatch.search_count(domain), 1)
        self.import_purchases(orders=orders)
        self.assertEqual(Mismatch.search_count(domain), 1, "noted once")
        self.assertEqual(self.import_purchases(payload={}).calls[-1][2].get('filter[updated_after]'),
                         '2026-11-30 00:00:00')
