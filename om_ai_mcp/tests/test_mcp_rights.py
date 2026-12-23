import json
import re
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.om_ai_mcp.models import om_ai_tool
from odoo.addons.om_ai_mcp.models.om_mcp_model_access import UNLISTED_SECRET_FIELD
from odoo.addons.om_ai_mcp.models.om_mcp_server import McpError

from .common import McpCommon


@tagged('post_install', '-at_install')
class TestMcpRights(McpCommon, TransactionCase):
    """AI apps may use everything the user may use."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()
        cls.Access = cls.env['om.mcp.model.access']
        cls.Access.search([]).unlink()
        cls._param('om_ai_mcp.access_mode', 'rights')
        cls.admin = new_test_user(cls.env, login='mcp_admin', name='MCP Admin',
                                  groups='base.group_system,base.group_partner_manager,om_ai.group_ai_manager,'
                                         'om_ai_mcp.group_mcp_user')

    def _create(self, model, values, **kwargs):
        return self.call('create_records', {'model': model, 'records': [values]}, **kwargs)

    def test_read_only_by_default(self):
        error, data, _info, _result = self.call('search_records', {'model': 'res.partner', 'filters': [
            {'field': 'id', 'operator': '=', 'value': self.partner.id}, ]})
        self.assertFalse(error, data)
        self.assertEqual(data['records'][0]['name'], 'MCP Test Partner')
        error, data, _info, _result = self.call('search_records', {'model': 'res.partner', 'filters': [
            {'field': 'country_id.code', 'operator': '=', 'value': 'BE'}]})
        self.assertFalse(error, data)
        self.assertNotIn('create_records', self.tool_names())
        self.assertTrue(self._create('res.partner', {'name': 'No'})[0])
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'No')]))
        # an unknown level is read only
        self._param('om_ai_mcp.rights_level', 'everything')
        self.assertTrue(self._create('res.partner', {'name': 'No'})[0])

    def test_levels(self):
        self._param('om_ai_mcp.rights_level', 'write')
        self.assertIn('create_records', self.tool_names())
        self.assertNotIn('delete_records', self.tool_names())
        error, data, _info, _result = self._create('res.partner', {'name': 'New Partner'})
        self.assertFalse(error, data)
        partner = self.env['res.partner'].search([('name', '=', 'New Partner')])
        self.assertTrue(partner)
        arguments = {'model': 'res.partner', 'record_ids': partner.ids}
        self.assertTrue(self.call('delete_records', arguments)[0])
        self.assertTrue(partner.exists())
        self._param('om_ai_mcp.rights_level', 'delete')
        self.assertFalse(self.call('delete_records', arguments)[0])
        self.assertFalse(partner.exists())
        # never more than the user may do, nor than a read-only key
        self.assertTrue(self._create('res.country', {'name': 'Atlantis', 'code': 'XX'})[0])
        self.assertTrue(self._create('res.partner', {'name': 'No'}, read_only=True)[0])

    def test_model_permissions_are_exceptions(self):
        self._param('om_ai_mcp.rights_level', 'write')
        access = self.Access.create({'model_id': self.env.ref('base.model_res_partner').id, 'perm_read': False})
        arguments = {'model': 'res.partner'}
        self.assertTrue(self.call('search_records', arguments)[0])
        self.assertTrue(self._create('res.partner', {'name': 'No'})[0])
        access.perm_read = True
        self.assertFalse(self.call('search_records', arguments)[0])
        self.assertTrue(self._create('res.partner', {'name': 'No'})[0])
        access.hidden_field_ids = self.env.ref('base.field_res_partner__email')
        error, data, _info, _result = self.call('model_fields', arguments)
        self.assertNotIn('email', [field['name'] for field in data['fields']])
        access.active = False
        self.assertTrue(self.call('search_records', arguments)[0])

    def test_closed_models(self):
        """An administrator's app cannot open more for itself or its users."""
        self._param('om_ai_mcp.rights_level', 'delete')
        admin = {'user': self.admin}
        model_id = self.env.ref('base.model_res_partner').id
        for model in ('om.mcp.model.access', 'om.mcp.limit', 'om.mcp.oauth.client', 'om.ai.tool', 'ir.config_parameter',
                      'ir.model.access', 'ir.rule', 'ir.actions.server', 'res.users.apikeys'):
            with self.subTest(model=model):
                self.assertTrue(self.call('search_records', {'model': model}, **admin)[0])
        self.assertTrue(self._create('om.mcp.model.access', {'model_id': model_id}, **admin)[0])
        self.assertFalse(self.call('search_records', {'model': 'res.users'}, **admin)[0])
        group = self.env.ref('base.group_system')
        for model, values in (
                ('res.users', {'name': 'Rogue', 'login': 'rogue', 'group_ids': [group.id]}),
                ('res.partner', {'name': 'Rogue', 'user_ids': [{'login': 'rogue', 'group_ids': [group.id]}]}),
                ('mail.template', {'name': 'Rogue'})):
            with self.subTest(model=model):
                self.assertTrue(self._create(model, values, **admin)[0])
        self.assertTrue(self.call('update_records', {
            'model': 'res.groups', 'record_ids': group.ids, 'values': {'user_ids': [self.mcp_user.id]}}, **admin)[0])
        self.assertFalse(self.env['res.users'].search([('login', '=', 'rogue')]))
        self.assertNotIn(group, self.mcp_user.all_group_ids)

    def test_hidden_keys(self):
        """Keys and codes stay out of the models that are not listed."""
        for name, hidden in (('google_calendar_rtoken', True), ('pin', True), ('consumer_key', True),
                             ('attendance_kiosk_key', True), ('shipping_policy', False), ('url_key', False)):
            self.assertEqual(bool(UNLISTED_SECRET_FIELD.search(name)), hidden, name)
        Model = self.env['res.partner'].with_context(om_mcp_test=True)
        Tool = self.env['om.ai.tool'].with_context(om_mcp_test=True)
        with patch.object(om_ai_tool, 'UNLISTED_SECRET_FIELD', re.compile('^ref$')):
            self.assertNotIn('ref', Tool._ai_fields_info(Model))
            self.Access.create({'model_id': self.env.ref('base.model_res_partner').id, 'perm_read': True})
            self.assertIn('ref', Tool._ai_fields_info(Model))

    def test_limit(self):
        self._param('om_ai_mcp.rights_level', 'delete')
        limit = self.env['om.mcp.limit'].create({'name': 'Reader', 'user_ids': self.mcp_user.ids, 'read_only': True})
        self.assertNotIn('create_records', self.tool_names())
        self.assertTrue(self._create('res.partner', {'name': 'No'})[0])
        limit.write({'read_only': False, 'other_models': 'none'})
        self.assertTrue(self.call('search_records', {'model': 'res.partner'})[0])

    def test_resources(self):
        content = self.dispatch('resources/read', {'uri': 'odoo://models'})[0]['contents'][0]
        models = {item['model']: item['allowed'] for item in json.loads(content['text'])['models']}
        self.assertEqual(models['res.partner'], ['read'])
        self.assertNotIn('om.mcp.log', models)
        self.assertLess(len(self.dispatch('resources/list')[0]['resources']), 10)

    def test_answer_size(self):
        self._param('om_ai_mcp.rights_level', 'write')
        self.partner.comment = 'word ' * 1000
        arguments = {'model': 'res.partner', 'record_id': self.partner.id, 'fields': ['comment']}
        self.assertFalse(self.call('read_record', arguments)[0])
        self._param('om_ai_mcp.max_answer_kb', 2)
        error, data, _info, _result = self.call('read_record', arguments)
        self.assertTrue(error)
        self.assertIn('too large', data)
        self.assertFalse(self.call('read_record', dict(arguments, fields=['name']))[0])
        with self.assertRaises(McpError):
            self.dispatch('resources/read', {'uri': 'odoo://record/res.partner/%s' % self.partner.id})
        # a change with an answer too large is not kept
        self._param('om_ai_mcp.max_answer_kb', 1)
        error, data, _info, _result = self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'Too Large %s %s' % (i, 'x' * 90)} for i in range(20)]})
        self.assertTrue(error)
        self.assertIn('Nothing was changed', data)
        self.assertFalse(self.env['res.partner'].search([('name', '=like', 'Too Large%')]))

    def test_networks(self):
        Server = self.env['om.mcp.server']
        self.assertTrue(Server._mcp_network_allowed('198.51.100.4'))
        self._param('om_ai_mcp.allowed_networks', '203.0.113.7, 10.0.0.0/8 2001:db8::/32')
        for address, allowed in (('203.0.113.7', True), ('203.0.113.8', False), ('10.200.3.4', True),
                                 ('::ffff:10.1.1.1', True), ('2001:db8::5', True), ('::1', False), ('', False)):
            self.assertEqual(Server._mcp_network_allowed(address), allowed, address)
        self._param('om_ai_mcp.allowed_networks', 'office')
        self.assertFalse(Server._mcp_network_allowed('10.0.0.1'))
        with self.assertRaises(ValidationError):
            self.env['res.config.settings'].create({'om_ai_mcp_allowed_networks': '10.0.0.1, office'})


@tagged('post_install', '-at_install')
class TestMcpRightsHttp(McpCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def rpc(self, method, params=None):
        return self.url_open(
            self._mcp_path(), data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}),
            headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'Authorization': 'Bearer %s' % self.key})

    def test_networks(self):
        self._param('om_ai_mcp.allowed_networks', '203.0.113.7')
        self.assertEqual(self.rpc('ping').status_code, 403)
        for path in ('register', 'token', 'revoke'):
            self.assertEqual(self.url_open('/mcp/oauth/%s' % path, data='{}').status_code, 403, path)
        self._param('om_ai_mcp.allowed_networks', '127.0.0.0/8, ::1')
        self.assertEqual(self.rpc('ping').status_code, 200)

    def test_log_content(self):
        params = {'name': 'update_records', 'arguments': {
            'model': 'res.partner', 'record_ids': [self.partner.id],
            'values': {'name': 'Renamed', 'api_key': 'S3CRET'}}}
        self.rpc('tools/call', params)
        log = self.env['om.mcp.log'].search([('method', '=', 'tools/call')], limit=1)
        self.assertFalse(log.request)
        self._param('om_ai_mcp.log_content', True)
        self.rpc('tools/call', params)
        log = self.env['om.mcp.log'].search([('method', '=', 'tools/call')], limit=1)
        self.assertIn('Renamed', log.request)
        self.assertNotIn('S3CRET', log.request)
        self.assertTrue(log.response)
        self.assertNotIn('request', log.with_user(self.mcp_user).fields_get())
        link = 'https://x.example/mcp/file/5/2/1700000000/abcDEF-123'
        text = log._content_text({'link': link, 'data': 'QUJD' * 100, 'text': json.dumps({'link': link})})
        self.assertNotIn('abcDEF', text)
        self.assertNotIn('QUJD', text)
