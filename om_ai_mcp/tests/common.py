import json
from datetime import timedelta

from odoo import fields
from odoo.tests import new_test_user


class McpCommon:
    """Users, keys and model permissions of the MCP tests."""

    @classmethod
    def _mcp_setup(cls):
        env = cls.env
        for key, value in (('om_ai_mcp.enabled', True), ('om_ai_mcp.oauth_enabled', True),
                           ('om_ai_mcp.oauth_registration', True), ('om_ai_mcp.rate_limit', 120),
                           ('om_ai_mcp.rate_window', 60), ('om_ai_mcp.batch_limit', 20),
                           ('om_ai_mcp.access_mode', 'listed')):
            cls._param(key, value)
        for key in ('om_ai_mcp.approval_delete', 'om_ai_mcp.approval_batch', 'om_ai_mcp.oauth_registration_approval',
                    'om_ai_mcp.text_limit', 'om_ai_mcp.link_hours',
                    'om_ai_mcp.rights_level', 'om_ai_mcp.max_answer_kb', 'om_ai_mcp.allowed_networks',
                    'om_ai_mcp.log_content', 'om_ai.tool_attachment_kb'):
            cls._param(key, False)
        env['om.mcp.model.access'].sudo().with_context(active_test=False).search([]).unlink()
        cls.mcp_user = new_test_user(env, login='mcp_user', name='MCP User',
                                     groups='base.group_user,base.group_partner_manager,om_ai_mcp.group_mcp_user',
                                     tz='Europe/Brussels')
        cls.plain_user = new_test_user(env, login='mcp_plain', name='Plain User',
                                       groups='base.group_user,om_ai.group_ai_user')
        cls.manager = new_test_user(env, login='mcp_manager', name='AI Manager',
                                    groups='base.group_user,base.group_partner_manager,om_ai.group_ai_manager,'
                                           'om_ai_mcp.group_mcp_user')
        Access = env['om.mcp.model.access'].sudo()
        cls.partner_access = Access.create({
            'model_id': env.ref('base.model_res_partner').id,
            'perm_create': True, 'perm_write': True, 'perm_unlink': True, 'perm_method': True,
            'allowed_methods': 'address_get, action_archive',
        })
        cls.country_access = Access.create({'model_id': env.ref('base.model_res_country').id})
        cls.key = cls._mcp_key(cls.mcp_user, 'mcp')
        cls.read_key = cls._mcp_key(cls.mcp_user, 'mcp_read')
        cls.key_id = env['res.users.apikeys'].sudo().search([('user_id', '=', cls.mcp_user.id),
                                                             ('scope', '=', 'mcp')], limit=1).id
        cls.partner = env['res.partner'].create({'name': 'MCP Test Partner', 'email': 'mcp@example.com'})

    @classmethod
    def _mcp_path(cls):
        """Where the MCP server answers on this database: /mcp, or its own
        path when another app serves /mcp."""
        return cls.env['ir.http']._om_mcp_paths()[0]

    @classmethod
    def _param(cls, key, value):
        Param = cls.env['ir.config_parameter'].sudo()
        if value is False or value is None:
            Param.search([('key', '=', key)]).unlink()
        elif isinstance(value, bool):
            Param.set_bool(key, value)
        elif isinstance(value, int):
            Param.set_int(key, value)
        else:
            Param.set_str(key, value)

    @classmethod
    def _mcp_key(cls, user, scope):
        return cls.env['res.users.apikeys'].with_user(user).sudo()._generate(
            scope, 'test %s' % scope, fields.Datetime.now() + timedelta(days=1))

    # ------------------------------------------------------------------
    # Calls inside the test transaction (no HTTP)
    # ------------------------------------------------------------------
    def dispatch(self, method, params=None, user=None, read_only=False, version='2025-06-18', key_id=None):
        user = user or self.mcp_user
        Server = self.env['om.mcp.server'].with_user(user).with_context(
            om_mcp_key_id=key_id or self.key_id, om_mcp_grant_id=False, om_mcp_read_only=read_only)
        info = {'protocol_version': version, 'read_only': read_only}
        return Server._mcp_dispatch(method, params, info), info

    def call(self, tool, arguments=None, **kwargs):
        """(is error, data, info) of a tools/call."""
        result, info = self.dispatch('tools/call', {'name': tool, 'arguments': arguments or {}}, **kwargs)
        text = result['content'][0]['text']
        try:
            data = json.loads(text)
        except ValueError:
            data = text
        return result['isError'], data, info, result

    def tool_names(self, **kwargs):
        result, _info = self.dispatch('tools/list', {}, **kwargs)
        return {tool['name'] for tool in result['tools']}
