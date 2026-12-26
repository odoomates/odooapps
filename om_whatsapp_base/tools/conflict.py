from psycopg2 import OperationalError, errorcodes
from psycopg2.errors import SerializationFailure, UniqueViolation
from werkzeug.exceptions import ServiceUnavailable

from odoo.http import request
from odoo.service.model import MAX_TRIES_ON_CONCURRENCY_FAILURE, PG_CONCURRENCY_ERRORS_TO_RETRY

# a value another transaction took first is there after one more try: when it
# is still refused, trying again does not help
UNIQUE_TRIES = 3


class WebhookConflict(SerializationFailure):
    """ A conflict Odoo runs the request again for. """
    pgcode = errorcodes.SERIALIZATION_FAILURE


def raise_conflict(error):
    """ For the webhooks, which record what a provider posts and only log what
    they cannot: raise ``error`` again when the database refused the change
    because of another transaction (two messages of a customer at the same
    moment). Odoo then runs the whole request again; when it is refused to the
    end, the provider gets an error and posts it again later. Any other error
    is left to the caller. """
    if not request:
        return
    environ = request.httprequest.environ
    if isinstance(error, OperationalError) and error.pgcode in PG_CONCURRENCY_ERRORS_TO_RETRY:
        tries = environ['om_whatsapp.tries'] = environ.get('om_whatsapp.tries', 0) + 1
        if tries >= MAX_TRIES_ON_CONCURRENCY_FAILURE:
            # a request of type json answers 200 with an error in it: the provider would not post it again
            raise ServiceUnavailable() from error
        raise error
    if isinstance(error, UniqueViolation):
        tries = environ['om_whatsapp.unique_tries'] = environ.get('om_whatsapp.unique_tries', 0) + 1
        if tries <= UNIQUE_TRIES:
            raise WebhookConflict(str(error)) from error
