from psycopg2.errors import UniqueViolation

from odoo.exceptions import ConcurrencyError
from odoo.http import request
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

# a value another transaction took first is there after one more try: when it
# is still refused, trying again does not help
UNIQUE_TRIES = 3


def raise_conflict(error):
    """ For the webhooks, which record what a provider posts and only log what
    they cannot: raise ``error`` again when the database refused the change
    because of another transaction (two messages of a customer at the same
    moment). Odoo then runs the whole request again; when it is refused to the
    end, the provider gets an error and posts it again later. Any other error
    is left to the caller. """
    if isinstance(error, (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY)):
        raise error
    if isinstance(error, UniqueViolation) and request:
        environ = request.httprequest.environ
        tries = environ['om_social.unique_tries'] = environ.get('om_social.unique_tries', 0) + 1
        if tries <= UNIQUE_TRIES:
            raise ConcurrencyError(str(error)) from error
