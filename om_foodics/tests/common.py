""" A Foodics API v5 answered from samples built after the examples of the public API documentation;
no call leaves the test. """
import copy
import json
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

REQUEST_PATH = 'odoo.addons.om_connector_base.tools.http.requests.request'
DAY = '2026-12-01'

VAT = {'id': 'tx-vat', 'name': 'VAT', 'rate': 15}
VAT_GROUP = {'id': 'tg-vat', 'name': 'VAT 15%', 'taxes': [VAT]}
LINE_VAT = [{'id': 'tx-vat', 'name': 'VAT', 'pivot': {'rate': 15, 'amount': 0}}]

BRANCHES = [
    {'id': 'br-1', 'name': 'Olaya', 'reference': 'B01', 'deleted_at': None},
    {'id': 'br-2', 'name': 'Malqa', 'reference': 'B02', 'deleted_at': None},
]
PAYMENT_METHODS = [
    {'id': 'pm-cash', 'name': 'Cash', 'code': 'CASH', 'type': 1},
    {'id': 'pm-card', 'name': 'Mada', 'code': 'MADA', 'type': 2},
    {'id': 'pm-house', 'name': 'House Account', 'code': 'HOUSE', 'type': 5},
]
CATEGORIES = [
    {'id': 'cat-1', 'name': 'Sandwiches'},
    {'id': 'cat-2', 'name': 'Drinks'},
]
PRODUCTS = [
    {'id': 'p-shaw', 'sku': 'SHW-01', 'barcode': '6281000000011', 'name': 'Chicken Shawarma', 'price': 23,
     'is_active': True, 'category': CATEGORIES[0], 'tax_group': VAT_GROUP,
     'branches': [{'id': 'br-2', 'name': 'Malqa', 'pivot': {'price': 25}}]},
    {'id': 'p-cola', 'sku': 'COLA', 'barcode': None, 'name': 'Cola', 'price': 5.75, 'is_active': True,
     'category': CATEGORIES[1], 'tax_group': VAT_GROUP, 'branches': []},
    {'id': 'p-fries', 'sku': 'FRY', 'barcode': None, 'name': 'Fries', 'price': 9.2, 'is_active': True,
     'category': CATEGORIES[0], 'tax_group': VAT_GROUP, 'branches': []},
]
OPTIONS = [
    {'id': 'mo-cheese', 'sku': 'CHS', 'name': 'Extra Cheese', 'price': 3.45,
     'modifier': {'id': 'm-1', 'name': 'Extras'}, 'tax_group': VAT_GROUP},
    {'id': 'mo-nogarlic', 'sku': 'NOG', 'name': 'No Garlic', 'price': 0,
     'modifier': {'id': 'm-1', 'name': 'Extras'}, 'tax_group': VAT_GROUP},
]
COMBOS = [
    {'id': 'cb-meal', 'name': 'Shawarma Meal', 'sku': 'MEAL', 'category': CATEGORIES[0],
     'sizes': [{'id': 'sz-1', 'name': 'Regular'}],
     'items': [
         {'id': 'it-1', 'name': 'Main', 'options': [
             {'id': 'io-1', 'sizes': {'sz-1': {'price': 20, 'product': {'id': 'p-shaw'}}}}]},
         {'id': 'it-2', 'name': 'Drink', 'options': [
             {'id': 'io-2', 'sizes': {'sz-1': {'price': 5, 'product': {'id': 'p-cola'}}}},
             {'id': 'io-3', 'sizes': {'sz-1': {'price': 6, 'product': {'id': 'p-fries'}}}}]},
     ]},
]
CHARGES = [
    {'id': 'ch-del', 'name': 'Delivery Fee', 'type': 1, 'value': 10, 'tax_group': VAT_GROUP},
]
CUSTOMERS = [
    {'id': 'cu-1', 'name': 'Sara Ahmed', 'dial_code': 966, 'phone': '501234567', 'email': 'sara@example.com',
     'house_account_balance': 120.5, 'addresses': [{'id': 'ad-1', 'name': 'Home', 'description': 'King Fahd Rd 12'}]},
    {'id': 'cu-2', 'name': 'Omar Khalid', 'dial_code': 966, 'phone': '502222222', 'email': None,
     'house_account_balance': 0, 'addresses': []},
]


def _payment(method, amount, at, tips=0):
    return {'amount': amount, 'tips': tips, 'added_at': at,
            'payment_method': next(m for m in PAYMENT_METHODS if m['id'] == method)}


def _line(product, quantity, unit_price, total, status=3, options=(), discount_amount=0, discount=None):
    return {'quantity': quantity, 'unit_price': unit_price, 'total_price': total, 'status': status,
            'discount_amount': discount_amount, 'discount': discount,
            'product': {'id': product, 'name': next(p['name'] for p in PRODUCTS if p['id'] == product)},
            'taxes': LINE_VAT, 'options': list(options), 'kitchen_notes': None}


def _option(option, quantity, unit_price, total):
    return {'quantity': quantity, 'unit_price': unit_price, 'total_price': total, 'taxes': LINE_VAT,
            'modifier_option': {'id': option, 'name': next(o['name'] for o in OPTIONS if o['id'] == option)}}


def _order(oid, reference, status, total, closed_at, products=(), payments=(), **extra):
    return {'id': oid, 'reference': reference, 'number': int(reference), 'type': extra.pop('type', 2),
            'status': status, 'business_date': extra.pop('business_date', DAY), 'guests': extra.pop('guests', 0),
            'total_price': total, 'subtotal_price': total, 'discount_amount': extra.pop('discount_amount', 0),
            'rounding_amount': extra.pop('rounding_amount', 0), 'closed_at': closed_at, 'created_at': closed_at,
            'branch': {'id': 'br-1', 'name': 'Olaya'}, 'customer': extra.pop('customer', None),
            'original_order': extra.pop('original_order', None), 'table': extra.pop('table', None),
            'kitchen_notes': None, 'customer_notes': extra.pop('customer_notes', None),
            'products': list(products), 'combos': extra.pop('combos', []), 'charges': extra.pop('charges', []),
            'payments': list(payments), 'meta': {'foodics': {'device_id': extra.pop('device', None)}}, **extra}


# the business day 2026-12-01 of the branch Olaya (business time zone +03:00; times in UTC)
ORDERS = [
    # 2 shawarmas with an extra cheese and a free option, cash
    _order('o-1', '00001', 4, 49.45, '2026-12-01 07:15:00', device='dev-1',
           products=[_line('p-shaw', 2, 23, 49.45, options=[_option('mo-cheese', 1, 3.45, 3.45),
                                                             _option('mo-nogarlic', 2, 0, 0)])],
           payments=[_payment('pm-cash', 49.45, '2026-12-01 07:15:00')]),
    # delivery to a customer: a cola with an order discount, fries void, a delivery fee, card
    _order('o-2', '00002', 4, 15.0, '2026-12-01 09:00:00', type=3, discount_amount=0.75,
           customer={'id': 'cu-1', 'name': 'Sara Ahmed'},
           products=[_line('p-cola', 1, 5.75, 5.75), _line('p-fries', 1, 9.2, 9.2, status=5)],
           charges=[{'amount': 10, 'tax_exclusive_amount': 8.7, 'charge': {'id': 'ch-del', 'name': 'Delivery Fee'},
                     'taxes': LINE_VAT}],
           payments=[_payment('pm-card', 15.0, '2026-12-01 09:00:00')]),
    # a combo meal, cash with a tip of 5
    _order('o-3', '00003', 4, 25.0, '2026-12-01 15:00:00', device='dev-2', combos=[{
        'quantity': 1, 'combo_size': {'id': 'sz-1', 'name': 'Regular', 'combo': {'id': 'cb-meal'}}, 'discount': None,
        'products': [_line('p-shaw', 1, 20, 20), _line('p-cola', 1, 5, 5)]}],
        payments=[_payment('pm-cash', 30.0, '2026-12-01 15:00:00', tips=5)]),
    # one of the two shawarmas of o-1 returned
    _order('o-4', '00004', 5, 23.0, '2026-12-01 16:00:00', device='dev-2', original_order={'id': 'o-1'},
           products=[_line('p-shaw', 1, 23, 23, status=6)],
           payments=[_payment('pm-cash', 23.0, '2026-12-01 16:00:00')]),
    # void: not imported
    _order('o-5', '00005', 7, 5.75, '2026-12-01 10:30:00', products=[_line('p-cola', 1, 5.75, 5.75)]),
    # a cola on the house account of a customer, no device
    _order('o-6', '00006', 4, 5.75, '2026-12-01 10:40:00', customer={'id': 'cu-1', 'name': 'Sara Ahmed'},
           products=[_line('p-cola', 1, 5.75, 5.75)], payments=[_payment('pm-house', 5.75, '2026-12-01 10:40:00')]),
]
# sum of the closed orders minus the return (tips are not in the Foodics totals)
DAY_TOTAL = 49.45 + 15.0 + 25.0 - 23.0 + 5.75
TILLS = [
    {'id': 'till-1', 'opened_at': '2026-12-01 05:00:00', 'closed_at': '2026-12-01 11:00:00',
     'opening_amount': 0, 'closing_amount': 49.45, 'device': {'id': 'dev-1'}, 'user': {'id': 'u-1', 'name': 'Ali'}},
    {'id': 'till-2', 'opened_at': '2026-12-01 10:00:00', 'closed_at': '2026-12-01 20:00:00',
     'opening_amount': 0, 'closing_amount': 7, 'device': {'id': 'dev-2'}, 'user': {'id': 'u-2', 'name': 'Huda'}},
]


def fake_response(status=200, payload=None):
    response = MagicMock(status_code=status, headers={})
    response.json.return_value = payload
    response.text = json.dumps(payload)
    return response


def page(items):
    return {'data': items, 'links': {'next': None},
            'meta': {'current_page': 1, 'last_page': 1, 'total': len(items)}}


class FakeFoodics:
    """ Answers the calls to the Foodics API made through ``requests.request``. ``routes`` maps
    ``"METHOD path"`` (the path after /v5/) to a body, a ``(status, body)`` tuple, or a callable taking
    ``(params, json)``. ``calls`` keeps ``(method, path, params)``. """

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, method, url, **kwargs):
        path = urlparse(url).path
        path = path.split('/v5/', 1)[1] if '/v5/' in path else path.lstrip('/')
        params = kwargs.get('params') or {}
        self.calls.append((method, path, params))
        key = f'{method} {path}'
        if key not in self.routes:
            raise AssertionError(f"Unexpected Foodics call {key}")
        answer = self.routes[key]
        if callable(answer):
            answer = answer(params, kwargs.get('json'))
        if isinstance(answer, tuple):
            return fake_response(*answer)
        return fake_response(200, answer)

    def paths(self):
        return [f'{c[0]} {c[1]}' for c in self.calls]


def orders_route(orders):
    """ /orders filtered by branch and business date, sorted by reference, after a reference. """
    def answer(params, _json):
        after = str(params.get('filter[reference_after]') or '0')
        found = [o for o in orders
                 if o['branch']['id'] == params.get('filter[branch_id]', o['branch']['id'])
                 and o['business_date'] == params.get('filter[business_date]', o['business_date'])
                 and str(o['reference']) > after]
        return page(sorted(found, key=lambda o: str(o['reference']))[:50])
    return answer


def default_routes(currency='USD', orders=None, tills=None):
    return {
        'GET whoami': {'data': {'business': {'id': 'biz-1', 'name': 'Shawarma House', 'reference': 100001}}},
        'GET settings': {'data': {'business_currency': currency, 'business_timezone': '+03:00',
                                  'tax_inclusive_pricing': True}},
        'GET branches': page(BRANCHES),
        'GET payment_methods': page(PAYMENT_METHODS),
        'GET taxes': page([VAT]),
        'GET tax_groups': page([VAT_GROUP]),
        'GET categories': page(CATEGORIES),
        'GET products': page(PRODUCTS),
        'GET modifier_options': page(OPTIONS),
        'GET combos': page(COMBOS),
        'GET charges': page(CHARGES),
        'GET customers': page(CUSTOMERS),
        'GET orders': orders_route(ORDERS if orders is None else orders),
        'GET tills': page(TILLS if tills is None else tills),
        'GET branch_business_days': page([]),
    }


@contextmanager
def mock_foodics(routes):
    fake = FakeFoodics(routes)
    with patch(REQUEST_PATH, side_effect=fake):
        yield fake


class FoodicsCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.env = cls.env(context={**cls.env.context, 'tracking_disable': True})
        cls.env.user.groups_id += cls.env.ref('om_connector_base.group_om_connector_manager') \
            + cls.env.ref('point_of_sale.group_pos_manager')
        cls.backend = cls.env['om.foodics.backend'].create({
            'name': 'Shawarma House', 'company_id': cls.company.id, 'access_token': 'token-1',
            'import_images': False, 'start_date': DAY,
        })

    @classmethod
    def routes(cls, **kwargs):
        return default_routes(cls.company.currency_id.name, **kwargs)

    @classmethod
    def connect(cls, routes=None):
        with mock_foodics(routes or cls.routes()) as fake:
            cls.backend.action_connect()
            cls.backend.action_create_payment_methods()
            cls.backend.action_create_points_of_sale()
        return fake

    @classmethod
    def import_menu(cls, routes=None):
        with mock_foodics(routes or cls.routes()) as fake:
            cls.backend._fdk_import_menu()
        return fake

    def branch(self, external_id='br-1'):
        return self.backend.branch_ids.filtered(lambda b: b.external_id == external_id)

    def foodics_order(self, external_id):
        return self.env['om.foodics.order'].search([('backend_id', '=', self.backend.id),
                                                    ('external_id', '=', external_id)]).record_id

    def import_day(self, orders=None, tills=None, **kwargs):
        from odoo import fields
        with mock_foodics(self.routes(orders=orders, tills=tills)) as fake:
            result = self.backend._fdk_import_day(self.branch(), fields.Date.to_date(DAY), **kwargs)
        return result, fake

    @staticmethod
    def sample(orders=None):
        return copy.deepcopy(ORDERS if orders is None else orders)
