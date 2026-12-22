from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
from werkzeug.routing import RoutingException

from odoo import api, models
from odoo.http import request

from ..controllers.body import bounded_bytes, max_body
from .om_mcp_oauth import MCP_PATH, METADATA_PATH, OAUTH_MAX_BODY, OAUTH_PATHS, OWN_MCP_PATH

# URLs this server leaves to another app that serves them too: it answers on
# OWN_MCP_PATH instead
SHARED_URLS = (MCP_PATH, METADATA_PATH + MCP_PATH)


def is_om_mcp_endpoint(endpoint):
    """Whether a routing endpoint belongs to a controller of this module."""
    owner = getattr(getattr(endpoint, 'func', None), '__self__', None)
    return owner is not None and any(
        cls.__module__.startswith('odoo.addons.om_ai_mcp.') for cls in type(owner).__mro__)


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _generate_routing_rules(cls, modules, converters):
        """Another app of the database may serve /mcp too (Odoo's own AI app
        does): two servers cannot share a URL, so this one steps aside there
        and answers on its own path only. Without this the other app would
        get some HTTP methods of /mcp and this one the others."""
        rules = list(super()._generate_routing_rules(modules, converters))
        taken = {url for url, endpoint in rules if url in SHARED_URLS and not is_om_mcp_endpoint(endpoint)}
        for url, endpoint in rules:
            if url in taken and is_om_mcp_endpoint(endpoint):
                continue
            yield url, endpoint

    @classmethod
    def _pre_dispatch(cls, rule, args):
        result = super()._pre_dispatch(rule, args)
        cls._om_mcp_limit_body()
        return result

    @classmethod
    def _om_mcp_limit_body(cls):
        """A route's max_content_length is not used on this version: the body
        of the MCP and OAuth requests is read here, before Odoo parses it, never
        more than their limit (RequestEntityTooLarge, answered as JSON)."""
        path = request.httprequest.path.rstrip('/')
        if path in OAUTH_PATHS:
            bounded_bytes(OAUTH_MAX_BODY)
        elif path in request.env['ir.http']._om_mcp_paths() and request.httprequest.method == 'POST':
            bounded_bytes(max_body())

    @classmethod
    def _handle_error(cls, exception):
        if isinstance(exception, RequestEntityTooLarge):
            response = cls._om_mcp_too_large()
            if response is not None:
                return response
        return super()._handle_error(exception)

    @classmethod
    def _om_mcp_too_large(cls):
        """The answer of the MCP server and its OAuth routes to a request
        larger than their limit: JSON the app can read, not a page."""
        path = request.httprequest.path.rstrip('/')
        if path in request.env['ir.http']._om_mcp_paths():
            return request.make_json_response({'jsonrpc': '2.0', 'id': None, 'error': {
                'code': -32600, 'message': 'The request is too large'}}, status=413)
        if path in OAUTH_PATHS:
            return request.make_json_response({'error': 'invalid_request',
                                               'error_description': 'The request is too large'}, status=413)
        return None

    @api.model
    def _om_mcp_paths(self):
        """Paths of the MCP server, the one to show first."""
        try:
            endpoint = self.routing_map().bind('localhost').match(MCP_PATH, method='POST')[0]
        except (HTTPException, RoutingException):
            endpoint = None
        if endpoint is not None and is_om_mcp_endpoint(endpoint):
            return (MCP_PATH, OWN_MCP_PATH)
        return (OWN_MCP_PATH,)
