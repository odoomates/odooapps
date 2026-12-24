import ipaddress
import json
import re

from odoo import api, models
from odoo.modules.module import get_manifest

PROTOCOL_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
LATEST_VERSION = PROTOCOL_VERSIONS[0]
DEFAULT_VERSION = '2025-03-26'

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

INSTRUCTIONS = (
    'Tools to work with Odoo records as the user who owns the key. '
    'Use find_models and model_fields to learn the model and field names first. '
    'Filters are lists of {field, operator, value} combined with AND; {any_of: [[...], [...]]} gives alternatives '
    'and {not: [...]} a negation. search_records returns next_offset when more records match. '
    'Tools that change data act at once: ask the user before you create, update or delete records. '
    'The tools that create, update or delete records accept dry_run=true to show what would change without saving. '
    'Dates and times are in UTC. Long texts are cut: read_record with the field names returns them in full.'
)
# the end of an error text that may show the inside of the server
ERROR_CUT = re.compile(r'(Traceback \(most recent call last\)|\n\s*(DETAIL|CONTEXT|HINT|LINE \d+):|\bSQL:)')
ERROR_MAX = 1000
NAME_MAX = 100


def one_line(value):
    """A name put in the instructions: one line, not too long."""
    return ' '.join(str(value or '').split())[:NAME_MAX]


def clean_error(error):
    """The text of an error for the client: no traceback, SQL or database details."""
    text = str(error.args[0] if isinstance(error, Exception) and error.args else error or '')
    match = ERROR_CUT.search(text)
    if match:
        text = text[:match.start()]
    return text.strip()[:ERROR_MAX] or 'Error'


def parse_networks(text):
    """(networks, invalid entries) of a list of addresses and networks separated
    by commas, spaces or lines."""
    networks, invalid = [], []
    for item in (text or '').replace(',', ' ').split():
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            invalid.append(item)
    return networks, invalid


class McpError(Exception):
    """A JSON-RPC error to send back to the client."""

    def __init__(self, code, message, data=None, status='error'):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data
        self.status = status


class OmMcpServer(models.AbstractModel):
    """The MCP protocol on top of the om_ai tool registry. The methods run in
    the environment of the user who owns the key (never as superuser)."""
    _name = 'om.mcp.server'
    _description = 'MCP Server'

    @api.model
    def _mcp_server_info(self):
        version = (get_manifest('om_ai_mcp') or {}).get('version', '1.0')
        return {'name': 'odoo-mcp', 'title': 'Odoo', 'version': version}

    @api.model
    def _mcp_instructions(self):
        extra = self.env['ir.config_parameter'].sudo().get_str('om_ai_mcp.instructions')
        return ' '.join(filter(None, [INSTRUCTIONS, self._mcp_user_context(), extra]))

    @api.model
    def _mcp_user_context(self):
        """Who is connected, so the AI does not guess the company or the time zone."""
        user = self.env.user
        others = ', '.join(one_line(name) for name in (user.company_ids - self.env.company).mapped('name'))
        text = 'You are connected as %s (%s), company %s, time zone %s.' % (
            one_line(user.name), one_line(user.login), one_line(self.env.company.name), user.tz or 'not set (UTC)')
        if others:
            text += ' The user may also work in: %s.' % others
        return text

    @api.model
    def _mcp_network_allowed(self, address):
        """Whether the address may reach the MCP server: any address when no
        network is set, none when no entry of the list is valid."""
        text = self.env['ir.config_parameter'].sudo().get_str('om_ai_mcp.allowed_networks')
        if not (text or '').strip():
            return True
        try:
            ip = ipaddress.ip_address(address or '')
        except ValueError:
            return False
        # an IPv4 address seen through an IPv6 socket
        ip = getattr(ip, 'ipv4_mapped', None) or ip
        return any(ip in network for network in parse_networks(text)[0])

    @api.model
    def _mcp_answer_size(self, result):
        """(size, limit) in KB of an answer, without its pictures and files, that
        have their own limits. A limit of 0 is no limit."""
        limit = max(0, self.env['ir.config_parameter'].sudo().get_int('om_ai_mcp.max_answer_kb', 0))
        if not limit:
            return 0, 0
        if isinstance(result, dict):
            result = {key: value for key, value in result.items() if key not in ('image', 'blob')}
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
        return -(-len(text.encode()) // 1024), limit

    @api.model
    def _mcp_capabilities(self):
        return {'tools': {'listChanged': False}}

    @api.model
    def _mcp_negotiate(self, requested):
        return requested if requested in PROTOCOL_VERSIONS else LATEST_VERSION

    # ------------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------------
    @api.model
    def _mcp_dispatch(self, method, params, info):
        """Answer one JSON-RPC request. ``info`` is a dict shared with the
        controller: protocol_version, read_only, and the log values (tool, model,
        status, error) are put in it."""
        if params is not None and not isinstance(params, dict):
            raise McpError(INVALID_PARAMS, 'params must be an object')
        params = params or {}
        if method == 'initialize':
            return self._mcp_initialize(params, info)
        if method == 'ping':
            return {}
        if method == 'tools/list':
            return self._mcp_tools_list(params, info)
        if method == 'tools/call':
            return self._mcp_tools_call(params, info)
        raise McpError(METHOD_NOT_FOUND, 'Method not found: %s' % method)

    @api.model
    def _mcp_initialize(self, params, info):
        requested = params.get('protocolVersion')
        if not isinstance(requested, str):
            raise McpError(INVALID_PARAMS, 'protocolVersion is required')
        version = self._mcp_negotiate(requested)
        info['protocol_version'] = version
        client = params.get('clientInfo') or {}
        if isinstance(client, dict):
            info['client_name'] = str(client.get('name') or '')[:100]
            info['client_version'] = str(client.get('version') or '')[:50]
        result = {
            'protocolVersion': version,
            'capabilities': self._mcp_capabilities(),
            'serverInfo': self._mcp_server_info(),
            'instructions': self._mcp_instructions(),
        }
        if version < '2025-06-18':
            result['serverInfo'].pop('title', None)
        return result

    @api.model
    def _mcp_tools_list(self, params, info):
        tools = self.env['om.ai.tool']._mcp_get_tools(read_only=info.get('read_only'))
        return {'tools': tools._mcp_spec(info['protocol_version'])}

    @api.model
    def _mcp_tools_call(self, params, info):
        name = params.get('name')
        arguments = params.get('arguments')
        if not isinstance(name, str) or not name:
            raise McpError(INVALID_PARAMS, 'name is required')
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise McpError(INVALID_PARAMS, 'arguments must be an object')
        info['tool'] = name[:100]
        if isinstance(arguments.get('model'), str):
            info['model'] = arguments['model'][:100]
        paused = self.env['om.ai']._ai_pause_message()
        if paused:
            info.update(status='denied', error=paused)
            return self._mcp_content({'error': paused}, info, is_error=True)
        Tool = self.env['om.ai.tool']
        tool = Tool._mcp_get_tools(read_only=info.get('read_only')).filtered(lambda t: t.code == name)
        if not tool:
            # a write tool asked with a read-only key, or a tool the user may not use
            hidden = Tool._get_available(codes=[name]).sudo().filtered('mcp_enabled')
            if hidden:
                info['status'] = 'denied'
                message = self.env._('This MCP key is read only.') \
                    if info.get('read_only') and not hidden.read_only \
                    else self.env._('This tool is not allowed for MCP clients: no model permission allows it.')
                info['error'] = message
                return self._mcp_content({'error': message}, info, is_error=True)
            raise McpError(INVALID_PARAMS, 'Unknown tool: %s' % name, status='denied')
        if tool.sudo().server_action_id.model_id:
            info['model'] = tool.sudo().server_action_id.model_id.model
        message = tool._ai_argument_problem(arguments)
        if message:
            info.update(status='tool_error', error=message)
            return self._mcp_content({'error': message}, info, is_error=True)
        status, result = tool._mcp_execute(arguments)
        if status != 'success':
            info.update(status=status, error=result.get('error') or result.get('message'))
        if isinstance(result, dict) and result.get('dry_run'):
            info['target'] = 'dry run'
        return self._mcp_content(result, info, is_error=status not in ('success', 'pending'))

    @api.model
    def _mcp_content(self, result, info, is_error=False):
        """Tool output as MCP content: the JSON as text, images as image content,
        and the structured content for the clients that know it."""
        content = []
        images = []
        if isinstance(result, dict) and isinstance(result.get('image'), dict):
            result = dict(result)
            image = result.pop('image')
            images.append({'type': 'image', 'data': image.get('data') or '',
                           'mimeType': image.get('mime_type') or 'image/png'})
        if isinstance(result, dict) and isinstance(result.get('blob'), dict):
            result = dict(result)
            blob = result.pop('blob')
            images.append({'type': 'resource', 'resource': {
                'uri': result.get('uri') or 'odoo://attachment/%s' % result.get('id'),
                'mimeType': blob.get('mime_type') or 'application/octet-stream',
                'blob': blob.get('data') or '',
            }})
        if is_error and isinstance(result, dict) and set(result) == {'error'}:
            text = str(result['error'])
        else:
            text = json.dumps(result, ensure_ascii=False, default=str)
        content.append({'type': 'text', 'text': text})
        content.extend(images)
        answer = {'content': content, 'isError': bool(is_error)}
        if not is_error and isinstance(result, dict) and info.get('protocol_version', DEFAULT_VERSION) >= '2025-06-18':
            answer['structuredContent'] = json.loads(json.dumps(result, default=str))
        return answer

