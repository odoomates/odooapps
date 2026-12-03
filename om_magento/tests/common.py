import json
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from urllib.parse import unquote, urlparse

from odoo.tests import TransactionCase

REQUEST_PATH = 'odoo.addons.om_connector_base.tools.http.requests.request'
BASE = 'https://shop.example.com'


def fake_response(status=200, payload=None):
    response = MagicMock(status_code=status, headers={})
    if isinstance(payload, str) and status >= 400:
        response.json.side_effect = ValueError('not JSON')
        response.text = payload
    else:
        response.json.return_value = payload
        response.text = json.dumps(payload)
    return response


def listing(items, total=None):
    return {'items': items, 'search_criteria': {}, 'total_count': len(items) if total is None else total}


class FakeMagento:
    """ Answers the calls to Magento made through ``requests.request``.

    ``routes`` maps ``"METHOD path"`` (the path after ``/rest/<code>/V1/``, unquoted) to an answer: a
    body (status 200), a ``(status, body)`` tuple, or a callable taking ``(params, json)``.
    ``calls`` keeps ``(method, path, params, json, headers)`` of every call. """

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def __call__(self, method, url, **kwargs):
        path = urlparse(url).path
        path = unquote(path.split('/V1/', 1)[1]) if '/V1/' in path else path
        params = kwargs.get('params') or {}
        body = kwargs.get('json')
        self.calls.append((method, path, params, body, kwargs.get('headers') or {}))
        key = f'{method} {path}'
        if key not in self.routes:
            raise AssertionError(f"Unexpected Magento call {key}")
        answer = self.routes[key]
        if callable(answer):
            answer = answer(params, body)
        if isinstance(answer, tuple):
            return fake_response(*answer)
        return fake_response(200, answer)

    def paths(self, method=None):
        return [f'{c[0]} {c[1]}' for c in self.calls if method is None or c[0] == method]

    def bodies(self, key):
        return [c[3] for c in self.calls if f'{c[0]} {c[1]}' == key]

    def params(self, key):
        return [c[2] for c in self.calls if f'{c[0]} {c[1]}' == key]


@contextmanager
def mock_magento(routes=None):
    fake = FakeMagento(routes)
    with patch(REQUEST_PATH, side_effect=fake):
        yield fake


def filters_of(params):
    """ ``{field: (value, condition)}`` of the searchCriteria of a call. """
    found = {}
    for key, value in params.items():
        if key.startswith('searchCriteria[filter_groups]') and key.endswith('[field]'):
            prefix = key[:-len('[field]')]
            found[value] = (params[f'{prefix}[value]'], params[f'{prefix}[condition_type]'])
    return found


class MagentoCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['om.magento.store'].create({
            'name': 'Demo',
            'base_url': 'shop.example.com',
            'access_token': 'tok_test',
        })


def address(**values):
    return {'firstname': 'Jane', 'lastname': 'Doe', 'company': '', 'street': ['1 Main Street'], 'city': 'Austin',
            'postcode': '73301', 'region_code': 'TX', 'country_id': 'US', 'telephone': '555-0100',
            'email': 'jane@example.com', **values}


def item(item_id, product_id, sku, qty, price, tax_percent=0.0, discount=0.0, product_type='simple', **extra):
    """ An order item, with its amounts as Magento computes them (prices without taxes). """
    row = price * qty
    tax = round((row - discount) * tax_percent / 100, 2)
    return {
        'item_id': item_id, 'product_id': product_id, 'sku': sku, 'name': sku, 'product_type': product_type,
        'qty_ordered': qty, 'price': price, 'price_incl_tax': round(price * (1 + tax_percent / 100), 2),
        'row_total': row, 'row_total_incl_tax': round(row * (1 + tax_percent / 100), 2), 'tax_percent': tax_percent,
        'tax_amount': tax, 'discount_amount': discount, 'discount_tax_compensation_amount': 0, **extra,
    }


def order(entity_id=5, status='processing', state='processing', items=None, total=0.0, paid=True, shipping=0.0,
          shipping_tax=0.0, customer_id=None, method='checkmo', refunded=0.0, **extra):
    return {
        'entity_id': entity_id, 'increment_id': f'00000000{entity_id}', 'status': status, 'state': state,
        'store_id': 1, 'created_at': '2026-11-16 09:00:00', 'updated_at': '2026-11-16 09:05:00',
        'order_currency_code': 'USD', 'grand_total': total, 'total_paid': total if paid else None,
        'total_invoiced': total if paid else None, 'total_refunded': refunded or None,
        'customer_email': 'jane@example.com', 'customer_firstname': 'Jane', 'customer_lastname': 'Doe',
        'customer_is_guest': not customer_id, 'customer_id': customer_id,
        'billing_address': address(), 'items': items or [],
        'shipping_amount': shipping, 'shipping_incl_tax': shipping + shipping_tax, 'shipping_tax_amount': shipping_tax,
        'shipping_discount_amount': 0, 'shipping_description': 'Flat Rate - Fixed' if shipping else None,
        'payment': {'method': method, 'additional_information': [method.title()]},
        'extension_attributes': {'shipping_assignments': [{'shipping': {
            'address': address(email=None), 'method': 'flatrate_flatrate' if shipping else None}}]},
        **extra,
    }


def simple_product(product_id, sku, name=None, price=10.0, visibility=4, **extra):
    return {'id': product_id, 'sku': sku, 'name': name or sku, 'type_id': 'simple', 'status': 1,
            'visibility': visibility, 'price': price, 'weight': 0.5, 'updated_at': '2026-11-16 09:00:00',
            'extension_attributes': {'website_ids': [1], 'category_links': [],
                                     'stock_item': {'item_id': product_id + 1000, 'manage_stock': True}},
            'custom_attributes': [{'attribute_code': 'url_key', 'value': sku.lower()}], **extra}
