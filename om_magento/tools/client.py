""" A small client of the Magento 2 REST API (``/rest/<store code>/V1/``). """
import logging
import math
import re
from urllib.parse import quote

from odoo.exceptions import UserError

from odoo.addons.om_connector_base.tools import RetryableJobError, request_with_retry

_logger = logging.getLogger(__name__)

PAGE_SIZE = 100
# the APIs of modules a store may not have: the Multi-Source Inventory (Magento 2.3.0 and newer, can be
# disabled; use the stock items instead) and the companies of Adobe Commerce B2B
OPTIONAL_APIS = [
    ('inventory/', "Multi-Source Inventory (its Inventory modules are disabled or missing: choose the Stock API "
                   "Stock Items on the store)"),
    ('company/', "B2B company (Adobe Commerce B2B only: untick Import Companies on the store)"),
]


class MagentoError(RetryableJobError):
    """ An error of the Magento server that may pass if the call is made again later. """


class MagentoUserError(UserError):
    """ Magento refused the call: making it again gives the same error. """


class MagentoAuthError(UserError):
    """ The access token is wrong, expired, or lacks a permission. """


def normalize_base_url(value):
    """ ``Shop.com/rest/V1`` → ``https://shop.com``; keeps a sub-folder (``https://example.com/shop``). """
    value = (value or '').strip()
    if not value:
        return value
    if not re.match(r'^https?://', value, re.I):
        value = 'https://' + value
    scheme, rest = value.split('://', 1)
    host, _sep, path = rest.partition('/')
    path = path.split('?')[0].split('#')[0].strip('/')
    # the address of the API or of the admin, pasted instead of the address of the store
    parts = path.split('/') if path else []
    for marker in ('rest', 'admin', 'index.php'):
        if marker in parts:
            parts = parts[:parts.index(marker)]
    path = '/'.join(parts)
    return f"{scheme.lower()}://{host.lower()}" + (f'/{path}' if path else '')


def quote_sku(sku):
    """ A SKU in an address: Magento SKUs may hold slashes and spaces. """
    return quote(str(sku), safe='')


def search_params(filters=(), page=1, page_size=PAGE_SIZE, sort=None, fields=None):
    """ The ``searchCriteria`` query of a list endpoint.

    :param filters: a list of groups, each a list of ``(field, value, condition)``; the filters of a
        group are joined by OR, the groups by AND. A ``(field, value, condition)`` alone is a group.
    :param sort: ``(field, 'ASC' or 'DESC')``
    :param fields: the ``fields`` parameter, to get only some fields of the items """
    params = {}
    for g, group in enumerate(filters or ()):
        if group and isinstance(group[0], str):
            group = [group]
        for i, (field, value, condition) in enumerate(group):
            key = f'searchCriteria[filter_groups][{g}][filters][{i}]'
            params[f'{key}[field]'] = field
            params[f'{key}[value]'] = value
            params[f'{key}[condition_type]'] = condition
    if sort:
        params['searchCriteria[sortOrders][0][field]'] = sort[0]
        params['searchCriteria[sortOrders][0][direction]'] = sort[1]
    params['searchCriteria[pageSize]'] = page_size
    params['searchCriteria[currentPage]'] = page
    if fields:
        params['fields'] = fields
    return params


def error_message(body, text=''):
    """ The message of a Magento error, its ``%1`` or ``%name`` placeholders filled. """
    if not isinstance(body, dict) or not body.get('message'):
        return (text or '')[:300]
    message = str(body['message'])
    parameters = body.get('parameters')
    if isinstance(parameters, list):
        for index, value in reversed(list(enumerate(parameters, 1))):
            message = message.replace(f'%{index}', str(value))
    elif isinstance(parameters, dict):
        for key, value in parameters.items():
            message = message.replace(f'%{key}', str(value))
    return message


class MagentoClient:
    """ Calls the REST API of one Magento 2 store with a bearer token.

    ``token_getter(refresh)`` gives the token; with ``refresh``, a new one (an admin token that
    expired). An integration token never changes. """

    def __init__(self, base_url, store_code, token_getter, *, session=None, sleep=None, timeout=60):
        self.base_url = base_url.rstrip('/')
        self.store_code = store_code or 'all'
        self.token_getter = token_getter
        self.session = session
        self.sleep = sleep
        self.timeout = timeout

    def url(self, path):
        return f"{self.base_url}/rest/{self.store_code}/V1/{path.lstrip('/')}"

    def request(self, method, path, *, params=None, json=None, auth=True, _retried=False):
        """ Make a call and give its body. A 404 gives None. """
        headers = {'Accept': 'application/json', 'User-Agent': 'Odoo Mates Magento Connector'}
        if auth:
            headers['Authorization'] = f'Bearer {self.token_getter(False)}'
        kwargs = {'sleep': self.sleep} if self.sleep else {}
        response = request_with_retry(method, self.url(path), session=self.session, timeout=self.timeout,
                                      params=params or None, json=json, headers=headers, **kwargs)
        status = response.status_code
        body = self._body(response)
        message = error_message(body, response.text)
        if status == 401 and auth and not _retried:
            # an admin token expires: one more try with a new one
            if self.token_getter(True):
                return self.request(method, path, params=params, json=json, auth=auth, _retried=True)
        if status in (401, 403):
            raise MagentoAuthError(f"Magento refused the access token of {self.base_url} (HTTP {status}): {message}")
        if status == 404:
            if 'Request does not match any route' in message:
                for prefix, feature in OPTIONAL_APIS:
                    if path.lstrip('/').startswith(prefix):
                        raise MagentoUserError(f"{self.base_url} has no {feature} API ({self.url(path)}): {message}")
                raise MagentoUserError(f"{self.base_url} has no Magento REST API at {self.url(path)}: {message}")
            return None
        if status == 429 or status >= 500:
            raise MagentoError(f"Magento is not available (HTTP {status}): {message}")
        if status >= 400:
            raise MagentoUserError(f"Magento refused the call (HTTP {status}): {message}")
        if body is None and (response.text or '').strip():
            raise MagentoUserError(f"{self.base_url} did not answer in JSON: is it a Magento 2 store, and is the "
                                   f"REST API reachable at {self.url(path)}?")
        return body

    @staticmethod
    def _body(response):
        try:
            return response.json()
        except ValueError:
            return None

    def get(self, path, params=None, **kwargs):
        return self.request('GET', path, params=params, **kwargs)

    def post(self, path, json=None, **kwargs):
        return self.request('POST', path, json=json, **kwargs)

    def put(self, path, json=None, **kwargs):
        return self.request('PUT', path, json=json, **kwargs)

    def search(self, path, filters=(), sort=None, fields=None, page_size=PAGE_SIZE):
        """ Every item of a list endpoint, page after page. Magento gives the last page again for a
        page past the end: the pages are counted from ``total_count``. """
        page = 1
        if fields:
            fields = f'items[{fields}],total_count'
        while True:
            body = self.get(path, search_params(filters, page, page_size, sort, fields)) or {}
            items = body.get('items') or []
            yield from items
            pages = math.ceil((body.get('total_count') or 0) / page_size)
            if not items or page >= pages:
                return
            page += 1
