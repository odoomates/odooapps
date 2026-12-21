""" Foodics inventory samples built after the examples of the public API documentation. """
from odoo.addons.om_foodics.tests.common import FoodicsCommon, mock_foodics, page

INVENTORY_CATEGORIES = [{'id': 'ic-1', 'name': 'Foodics Meat', 'reference': 'IC1', 'deleted_at': None}]
ITEMS = [
    {'id': 'ii-chicken', 'sku': 'ING-CHK', 'barcode': None, 'name': 'Chicken Breast', 'storage_unit': 'KG',
     'ingredient_unit': 'Gram', 'storage_to_ingredient_factor': 1000, 'costing_method': 1, 'cost': 20,
     'category': {'id': 'ic-1'}, 'deleted_at': None},
    {'id': 'ii-bread', 'sku': 'ING-BRD', 'barcode': None, 'name': 'Saj Bread', 'storage_unit': 'Piece',
     'ingredient_unit': 'Piece', 'storage_to_ingredient_factor': 1, 'costing_method': 1, 'cost': 0.5,
     'category': None, 'deleted_at': None},
    # the cola of the menu is also an inventory item (same SKU)
    {'id': 'ii-cola', 'sku': 'COLA', 'barcode': None, 'name': 'Cola Can', 'storage_unit': 'Can',
     'ingredient_unit': 'Can', 'storage_to_ingredient_factor': 1, 'costing_method': 1, 'cost': 1.2,
     'is_product': True, 'category': None, 'deleted_at': None},
    # an Odoo product of the user, found by its barcode
    {'id': 'ii-oil', 'sku': 'ING-OIL', 'barcode': '6290000000001', 'name': 'Oil', 'storage_unit': 'Liter',
     'ingredient_unit': 'ml', 'storage_to_ingredient_factor': 1000, 'costing_method': 1, 'cost': 9,
     'category': None, 'deleted_at': None},
]
WAREHOUSES = [{'id': 'wh-1', 'name': 'Central Kitchen', 'reference': 'CK', 'deleted_at': None}]
LEVELS = {
    'br-1': [{'id': 'ii-chicken', 'pivot': {'quantity': 12.5, 'cost_per_unit': 20}},
             {'id': 'ii-bread', 'pivot': {'quantity': 200, 'cost_per_unit': 0.5}}],
    'br-2': [{'id': 'ii-bread', 'pivot': {'quantity': 10, 'cost_per_unit': 0.5}}],
    'wh-1': [{'id': 'ii-chicken', 'pivot': {'quantity': 40, 'cost_per_unit': 20}}],
}


def _transaction(tid, kind, branch, items, business_date='2026-12-02', status=4, posted='2026-12-02 12:00:00',
                 **extra):
    return {'id': tid, 'reference': extra.pop('reference', tid.upper()), 'type': kind, 'status': status,
            'business_date': business_date, 'branch': {'id': branch}, 'posted_at': posted, 'updated_at': posted,
            'items': [{'id': item, 'pivot': {'quantity': quantity, 'cost': 0}} for item, quantity in items],
            **extra}


TRANSACTIONS = [
    _transaction('t-send', 2, 'wh-1', [('ii-chicken', 10)], other_branch={'id': 'br-1'}),
    _transaction('t-receive', 6, 'br-1', [('ii-chicken', 10)], other_branch={'id': 'wh-1'}),
    _transaction('t-waste', 3, 'br-1', [('ii-chicken', 0.5)], reason={'id': 'rs-1', 'name': 'Spoiled'}),
    _transaction('t-sales', 8, 'br-1', [('ii-bread', 3)], order={'id': 'o-1'}),
    _transaction('t-draft', 3, 'br-1', [('ii-bread', 50)], status=1),
]
COUNTS = [
    {'id': 'cnt-1', 'reference': 'IC-0001', 'status': 2, 'business_date': '2026-12-02',
     'updated_at': '2026-12-02 22:00:00', 'branch': {'id': 'br-1'},
     'items': [{'id': 'ii-bread', 'pivot': {'quantity': 195, 'variance_quantity': -2}}]},
    {'id': 'cnt-2', 'reference': 'IC-0002', 'status': 1, 'business_date': '2026-12-02',
     'updated_at': '2026-12-02 22:00:00', 'branch': {'id': 'br-1'},
     'items': [{'id': 'ii-bread', 'pivot': {'quantity': 0, 'variance_quantity': -199}}]},
]


def by_status(objects):
    def answer(params, _json):
        status = params.get('filter[status]')
        return page([o for o in objects if status is None or o['status'] == status])
    return answer


def stock_routes(routes, transactions=None, counts=None, levels=None):
    routes.update({
        'GET inventory_item_categories': page(INVENTORY_CATEGORIES),
        'GET warehouses': page(WAREHOUSES),
        'GET inventory_items': page(ITEMS),
        'GET inventory_transactions': by_status(TRANSACTIONS if transactions is None else transactions),
        'GET inventory_counts': by_status(COUNTS if counts is None else counts),
    })
    # read by the purchase bridge with the inventory items, when installed
    routes.setdefault('GET suppliers', page([]))
    for item in ITEMS:
        routes[f"GET inventory_items/{item['id']}"] = {'data': item}
    for location in LEVELS:
        rows = LEVELS[location] if levels is None else levels.get(location, [])
        routes[f'GET inventory_levels/{location}'] = page(rows)
    return routes


class FoodicsStockCommon(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.oil = cls.env['product.product'].create({
            'name': 'Sunflower Oil 1L', 'barcode': '6290000000001', 'is_storable': True,
            'uom_id': cls.env.ref('uom.product_uom_litre').id, 'uom_po_id': cls.env.ref('uom.product_uom_litre').id})
        cls.connect()
        cls.import_menu()

    @classmethod
    def routes(cls, transactions=None, counts=None, levels=None, **kwargs):
        return stock_routes(super().routes(**kwargs), transactions, counts, levels)

    def import_inventory(self, **kwargs):
        with mock_foodics(self.routes(**kwargs)) as fake:
            self.backend._fdk_import_inventory()
        return fake

    def import_stock(self, payload=None, **kwargs):
        with mock_foodics(self.routes(**kwargs)) as fake:
            self.backend._fdk_import_stock(
                payload if payload is not None else {'date_from': '2026-12-01', 'date_to': '2026-12-03'})
        return fake

    def item(self, external_id):
        return self.env['om.foodics.inventory.item']._fdk_record(self.backend, external_id)

    def location(self, external_id='br-1'):
        return self.backend._fdk_stock_location(external_id)

    @staticmethod
    def qty(product, location):
        return product.with_context(location=location.id).qty_available
