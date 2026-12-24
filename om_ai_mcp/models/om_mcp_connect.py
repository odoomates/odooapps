import json

from markupsafe import Markup

from odoo import api, fields, models
from odoo.http import request
from odoo.http.router import db_list

from odoo.addons.base.models.res_users import check_identity
from .om_mcp_oauth import MCP_PATH, OWN_MCP_PATH

BRIDGE_NAME = 'odoo_mcp_bridge.py'
BRIDGE_PATH = '/om_ai_mcp/static/bridge/%s' % BRIDGE_NAME


class OmMcpConnect(models.TransientModel):
    """How to connect an AI app: the endpoint and examples of client configs."""
    _name = 'om.mcp.connect'
    _description = 'Connect an AI App'

    endpoint = fields.Char(string='MCP Endpoint', compute='_compute_help')
    database = fields.Char(compute='_compute_help')
    enabled = fields.Boolean(compute='_compute_help')
    oauth_enabled = fields.Boolean(string='OAuth Sign-In', compute='_compute_help')
    key_count = fields.Integer(string='My MCP Keys', compute='_compute_help')
    own_path = fields.Boolean(compute='_compute_help')
    examples = fields.Html(compute='_compute_help', sanitize=False)
    test_result = fields.Html(readonly=True, sanitize=False)

    @api.depends_context('uid')
    def _compute_help(self):
        base_url = self.get_base_url().rstrip('/')
        paths = self.env['ir.http']._om_mcp_paths()
        endpoint = base_url + paths[0]
        database = self.env.cr.dbname
        try:
            host = request.httprequest.environ.get('HTTP_HOST') if request else None
            several = len(db_list(force=True, host=host)) > 1
        except Exception:  # noqa: BLE001 - the list may be disabled
            several = True
        enabled = bool(self.env['ir.config_parameter'].sudo().get_bool('om_ai_mcp.enabled'))
        oauth_enabled = bool(self.env['ir.config_parameter'].sudo().get_bool('om_ai_mcp.oauth_enabled'))
        key_count = self.env['res.users.apikeys'].sudo().search_count([
            ('user_id', '=', self.env.uid), ('scope', 'in', ('mcp', 'mcp_read'))])
        examples = self._examples(endpoint, database if several else None, oauth_enabled)
        for wizard in self:
            wizard.endpoint = endpoint
            wizard.database = database
            wizard.enabled = enabled
            wizard.oauth_enabled = oauth_enabled
            wizard.key_count = key_count
            wizard.own_path = MCP_PATH not in paths
            wizard.examples = examples

    def _examples(self, endpoint, database, oauth=False):
        key = '<your MCP key>'
        headers = {'Authorization': 'Bearer %s' % key}
        if database:
            headers['X-Odoo-Database'] = database
        remote_args = ['-y', 'mcp-remote', endpoint, '--header', 'Authorization:${ODOO_AUTH}']
        remote_env = {'ODOO_AUTH': 'Bearer %s' % key}
        if database:
            remote_args += ['--header', 'X-Odoo-Database:%s' % database]
        claude_desktop = {'mcpServers': {'odoo': {'command': 'npx', 'args': remote_args, 'env': remote_env}}}
        bridge_env = {'ODOO_MCP_KEY': key}
        if database:
            bridge_env['ODOO_MCP_DATABASE'] = database
        bridge = {'mcpServers': {'odoo': {'command': 'python3', 'args': ['/path/to/%s' % BRIDGE_NAME, endpoint],
                                          'env': bridge_env}}}
        cursor = {'mcpServers': {'odoo': {'url': endpoint, 'headers': headers}}}
        vscode_headers = dict(headers, Authorization='Bearer ${input:odoo-mcp-key}')
        vscode = {
            'servers': {'odoo': {'type': 'http', 'url': endpoint, 'headers': vscode_headers}},
            'inputs': [{'type': 'promptString', 'id': 'odoo-mcp-key', 'description': 'Odoo MCP key',
                        'password': True}],
        }
        header_flags = ' '.join('--header "%s: %s"' % item for item in headers.items())
        claude_code = 'claude mcp add --transport http odoo %s %s' % (endpoint, header_flags)
        inspector = 'npx @modelcontextprotocol/inspector --cli %s --transport http --method tools/list %s' % (
            endpoint, header_flags)
        sections = []
        if oauth:
            sections += [
                (self.env._('Claude.ai and Claude Desktop with OAuth (no key)'),
                 self.env._('Settings > Connectors > Add custom connector, then paste this URL. The app opens Odoo: '
                            'sign in, choose whether the app may change data and allow it. Disconnect it in MCP '
                            'Server > Connected Apps.'),
                 endpoint),
                (self.env._('ChatGPT with OAuth'),
                 self.env._('Turn on Developer Mode, then Settings > Apps & Connectors > Create, paste this URL and '
                            'choose OAuth. ChatGPT opens Odoo to sign in when you connect.'),
                 endpoint),
                (self.env._('Microsoft Copilot Studio with OAuth'),
                 self.env._('In your agent: Tools > Add a tool > Model Context Protocol, paste this URL and choose '
                            'OAuth 2.0 with dynamic discovery. Copilot Studio registers itself and opens Odoo to '
                            'sign in.'),
                 endpoint),
                (self.env._('Claude Code with OAuth'),
                 self.env._('Run in a terminal, then type /mcp in Claude Code and choose Authenticate:'),
                 'claude mcp add --transport http odoo %s' % endpoint),
            ]
        sections += [
            (self.env._('Claude Desktop with a key'),
             self.env._('Settings > Developer > Edit Config opens claude_desktop_config.json. The mcp-remote bridge '
               '(Node.js) forwards to the Odoo endpoint with your key. Restart Claude Desktop afterwards.'),
             json.dumps(claude_desktop, indent=2)),
            (self.env._('Apps that start local servers, with the Odoo bridge (no Node.js)'),
             self.env._('Download the bridge from %(url)s (a Python 3 script without other needs) and add it to the '
               'configuration of the app, for example claude_desktop_config.json. On Windows the command is python.',
               url=self.get_base_url().rstrip('/') + BRIDGE_PATH),
             json.dumps(bridge, indent=2)),
            (self.env._('Claude Code'), self.env._('Run in a terminal:'), claude_code),
            (self.env._('Cursor'), self.env._('Add to ~/.cursor/mcp.json (or .cursor/mcp.json in a project):'),
             json.dumps(cursor, indent=2)),
            (self.env._('VS Code'),
             self.env._('Add to .vscode/mcp.json; VS Code asks for the key once and keeps it secret:'),
             json.dumps(vscode, indent=2)),
            (self.env._('MCP Inspector'),
             self.env._('Run npx @modelcontextprotocol/inspector, choose the Streamable HTTP transport, enter the '
                        'URL and an Authorization header with Bearer and your key. Or list the tools from a '
                        'terminal:'),
             inspector),
        ]
        parts = []
        for title, text, code in sections:
            parts.append(Markup('<h4 class="mt-4">%s</h4><p class="text-muted mb-1">%s</p>'
                                '<pre class="bg-light border rounded p-2 mb-0" style="white-space: pre-wrap;">'
                                '%s</pre>') % (title, text, code))
        return Markup('').join(parts)

    def _compute_display_name(self):
        for wizard in self:
            wizard.display_name = self.env._('Connect an AI App')

    @api.model
    def _action_open(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Connect an AI App'),
            'res_model': self._name,
            'res_id': self.create({}).id,
            'views': [(self.env.ref('om_ai_mcp.om_mcp_connect_view_form').id, 'form')],
            'target': 'current',
        }

    def _new_key(self, scope, name):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.users.apikeys.description',
            'name': self.env._('Create MCP Key'),
            'target': 'new',
            'views': [(False, 'form')],
            'context': {'default_scope': scope, 'default_name': name},
        }

    @check_identity
    def action_new_key(self):
        return self._new_key('mcp', 'MCP')

    @check_identity
    def action_new_read_key(self):
        return self._new_key('mcp_read', 'MCP read only')

    def action_my_keys(self):
        return self.env['ir.actions.act_window']._for_xml_id('om_ai_mcp.om_mcp_key_action')

    # ------------------------------------------------------------------
    # Test the connection
    # ------------------------------------------------------------------
    def action_test_connection(self):
        """Check what an AI app of the current user would get, inside Odoo:
        nothing is changed."""
        self.ensure_one()
        checks = self._test_checks()
        icons = {'ok': ('check', 'text-success'), 'warning': ('warning', 'text-warning'),
                 'error': ('close', 'text-danger')}
        rows = [Markup('<li class="mb-1"><i class="oi oi-fw %s me-1" data-icon="%s" role="img" aria-label="%s"></i>'
                       '%s</li>') % (icons[level][1], icons[level][0], level, text) for level, text in checks]
        self.test_result = Markup('<ul class="list-unstyled mb-0">%s</ul>') % Markup('').join(rows)
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('om_ai_mcp.om_mcp_connect_view_form').id, 'form')],
            'target': 'current',
        }

    def _test_checks(self):
        """[(level, text)] with level ok, warning or error."""
        params = self.env['ir.config_parameter'].sudo()
        checks = []
        if params.get_bool('om_ai_mcp.enabled'):
            checks.append(('ok', self.env._('The MCP server is on.')))
        else:
            checks.append(('error', self.env._('The MCP server is off: turn it on in Settings > AI > MCP Server.')))
        if self.env.user.has_group('om_ai_mcp.group_mcp_user'):
            checks.append(('ok', self.env._('Your user may connect AI apps.')))
        else:
            checks.append(('error', self.env._('Your user is not an MCP user: ask your administrator for the access.')))
        base = self.get_base_url()
        if base.startswith('https://'):
            checks.append(('ok', self.env._('Odoo is reached at %s.', base)))
        else:
            checks.append(('warning', self.env._(
                'Odoo is reached at %s, without https: apps that run in the cloud (Claude.ai, ChatGPT, Copilot) need '
                'a public https address. Apps on this computer work.', base)))
        if self.own_path:
            checks.append(('warning', self.env._(
                'Another app of this database answers on %(mcp)s: this server answers on %(own)s, the endpoint '
                'shown above. Full MCP keys open that other server too, where the model permissions of this one do '
                'not apply.', mcp=MCP_PATH, own=OWN_MCP_PATH)))
        if self.env['ir.config_parameter'].sudo().get_str('om_ai_mcp.allowed_networks'):
            checks.append(('warning', self.env._(
                'Only some networks may reach the MCP server (Settings > AI > MCP Server > Allowed Networks): apps in '
                'the cloud connect from the addresses of their provider.')))
        checks += self._test_server()
        return checks

    def _test_server(self):
        """Ask the MCP server, in a savepoint, what an app with a full key gets."""
        Server = self.env['om.mcp.server'].with_context(om_mcp_key_id=-1, om_mcp_grant_id=False,
                                                        om_mcp_read_only=False)
        info = {'protocol_version': '2025-06-18', 'read_only': False}
        try:
            with self.env.cr.savepoint() as savepoint:
                tools = Server._mcp_dispatch('tools/list', {}, info)['tools']
                models_count = len(Server._mcp_readable_models())
                prompts = Server._mcp_dispatch('prompts/list', {}, info)['prompts']
                savepoint.close(rollback=True)
        except Exception as error:  # shown to the user, the check changes nothing
            return [('error', self.env._('The MCP server failed to answer: %s', error))]
        checks = [('ok', self.env._('Tools offered to your apps: %(count)s (%(names)s).', count=len(tools),
                           names=', '.join(tool['name'] for tool in tools)))]
        if models_count > 0 and self.env['om.mcp.model.access']._rights_level():
            checks.append(('ok', self.env._('Models open to your AI apps, from your own access rights: %s.',
                                            models_count)))
        elif models_count > 0:
            checks.append(('ok', self.env._('Models open to AI apps: %s.', models_count)))
        else:
            checks.append(('warning', self.env._('No model is open to AI apps yet: add them in MCP Server > Model '
                                        'Permissions.')))
        checks.append(('ok', self.env._('Prompts offered: %s.', len(prompts))))
        if self.oauth_enabled:
            checks.append(('ok', self.env._('OAuth sign-in is on: apps connect with the endpoint URL only.')))
        elif not self.key_count:
            checks.append(('warning', self.env._('OAuth sign-in is off and you have no MCP key: create a key first.')))
        return checks
