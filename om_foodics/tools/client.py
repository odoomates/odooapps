""" A small client of the Foodics API v5 (https://apidocs.foodics.com). """
import logging

from odoo.exceptions import UserError

from odoo.addons.om_connector_base.tools import RetryableJobError, request_with_retry

_logger = logging.getLogger(__name__)

API_URLS = {
    'live': 'https://api.foodics.com',
    'sandbox': 'https://api-sandbox.foodics.com',
}
CONSOLE_URLS = {
    'live': 'https://console.foodics.com',
    'sandbox': 'https://console-sandbox.foodics.com',
}
# /orders cannot be read page by page past this page: it is read by reference instead
ORDER_PAGE_LIMIT = 10


class FoodicsError(RetryableJobError):
    """ An error of the Foodics server (rate limit, server error) that may pass later. """


class FoodicsUserError(UserError):
    """ Foodics refused the call: making it again gives the same error. """


class FoodicsAuthError(UserError):
    """ The access token is wrong, revoked, or lacks a scope. """


def error_message(body, text=''):
    if isinstance(body, dict):
        message = body.get('message') or body.get('error_description') or body.get('error')
        errors = body.get('errors')
        if isinstance(errors, dict):
            details = '; '.join(f"{key}: {', '.join(map(str, value)) if isinstance(value, list) else value}"
                                for key, value in errors.items())
            message = f"{message or ''} {details}".strip()
        if message:
            return str(message)[:500]
    return (text or '')[:300]


class FoodicsClient:
    """ Calls the Foodics API of one business with its access token. """

    def __init__(self, environment, token, *, session=None, sleep=None, timeout=60):
        self.environment = environment if environment in API_URLS else 'live'
        self.token = (token or '').strip()
        self.session = session
        self.sleep = sleep
        self.timeout = timeout

    @property
    def base_url(self):
        return f"{API_URLS[self.environment]}/v5"

    def url(self, path):
        return f"{self.base_url}/{path.lstrip('/')}"

    def request(self, method, path, *, params=None, json=None):
        """ Make a call and give its body. A 404 gives None. """
        if not self.token:
            raise FoodicsAuthError("No Foodics access token: connect the account first.")
        headers = {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.token}',
            'User-Agent': 'Odoo Mates Foodics Connector',
        }
        kwargs = {'sleep': self.sleep} if self.sleep else {}
        response = request_with_retry(method, self.url(path), session=self.session, timeout=self.timeout,
                                      params=params or None, json=json, headers=headers, **kwargs)
        status = response.status_code
        body = self._body(response)
        message = error_message(body, response.text)
        if status == 401:
            raise FoodicsAuthError(f"Foodics refused the access token (HTTP 401): {message}")
        if status == 403:
            raise FoodicsAuthError(f"The Foodics access token has no permission for {path} (HTTP 403): {message}")
        if status == 404:
            return None
        if status == 429 or status >= 500:
            raise FoodicsError(f"Foodics is not available (HTTP {status}): {message}")
        if status >= 400:
            raise FoodicsUserError(f"Foodics refused the call {path} (HTTP {status}): {message}")
        return body

    @staticmethod
    def _body(response):
        try:
            return response.json()
        except ValueError:
            return None

    def get(self, path, params=None):
        """ The ``data`` of a GET call, or None (not found). """
        body = self.request('GET', path, params=params)
        return body.get('data') if isinstance(body, dict) else None

    def list(self, path, params=None):
        """ Every object of a list endpoint, page after page. """
        page = 1
        while True:
            body = self.request('GET', path, params={**(params or {}), 'page': page}) or {}
            items = body.get('data') or []
            yield from items
            meta = body.get('meta') or {}
            last_page = meta.get('last_page')
            has_next = (body.get('links') or {}).get('next')
            if not items or (last_page and page >= last_page) or (last_page is None and not has_next):
                return
            page += 1

    def list_orders(self, params=None, after='0'):
        """ Every order of the filters ``params``, in the order of their reference, read 50 by 50 after the
        reference ``after`` (the way Foodics asks for: /orders stops after its 10th page). """
        after = str(after or '0')
        while True:
            query = {**(params or {}), 'sort': 'reference', 'filter[reference_after]': after}
            body = self.request('GET', 'orders', params=query) or {}
            items = body.get('data') or []
            yield from items
            last = items[-1].get('reference') if items else None
            if len(items) < 50 or not last or str(last) == after:
                return
            after = str(last)

    @staticmethod
    def exchange_code(environment, client_id, client_secret, code, redirect_uri, session=None):
        """ The access token of an authorization code of the OAuth flow. """
        url = f"{API_URLS.get(environment, API_URLS['live'])}/oauth/token"
        response = request_with_retry('POST', url, session=session, timeout=30, json={
            'grant_type': 'authorization_code',
            'code': code,
            'client_id': client_id,
            'client_secret': client_secret,
            'redirect_uri': redirect_uri,
        }, headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
        body = FoodicsClient._body(response)
        if response.status_code >= 400 or not isinstance(body, dict) or not body.get('access_token'):
            raise FoodicsAuthError(
                f"Foodics gave no access token (HTTP {response.status_code}): {error_message(body, response.text)}")
        return body['access_token']
