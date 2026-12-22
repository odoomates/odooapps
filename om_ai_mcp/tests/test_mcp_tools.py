import base64
import json

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from odoo.addons.om_ai_mcp.models.om_mcp_server import McpError, clean_error

from .common import McpCommon


@tagged('post_install', '-at_install')
class TestMcpTools(McpCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    # ------------------------------------------------------------------
    # Protocol and registry
    # ------------------------------------------------------------------
    def test_initialize(self):
        result, info = self.dispatch('initialize', {'protocolVersion': '2025-06-18', 'clientInfo': {'name': 'test'}})
        self.assertEqual(result['protocolVersion'], '2025-06-18')
        self.assertEqual(info['client_name'], 'test')
        self.assertIn('MCP User (mcp_user)', result['instructions'])
        self.assertIn('Europe/Brussels', result['instructions'])
        result, _info = self.dispatch('initialize', {'protocolVersion': '1999-01-01'})
        self.assertEqual(result['protocolVersion'], '2025-11-25')
        with self.assertRaises(McpError):
            self.dispatch('nothing/here')

    def test_tools_list_read_only(self):
        names = self.tool_names()
        self.assertTrue({'search_records', 'create_records', 'update_records', 'delete_records',
                         'call_model_method'} <= names)
        read_names = self.tool_names(read_only=True)
        self.assertIn('search_records', read_names)
        self.assertFalse({'create_records', 'update_records', 'delete_records', 'call_model_method',
                          'post_message'} & read_names)
        error, data, info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'X'}}, read_only=True)
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')
        self.assertEqual(self.partner.name, 'MCP Test Partner')

    def test_read_only_check_on_write(self):
        """A write that reaches the tool with a read-only key is refused by the tool itself."""
        Tool = self.env['om.ai.tool'].with_user(self.mcp_user).with_context(
            om_mcp_key_id=self.key_id, om_mcp_read_only=True)
        tool = self.env.ref('om_ai.tool_update_records')
        status, result = Tool.browse(tool.id)._mcp_execute({
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'Changed'}})
        self.assertEqual(status, 'denied')
        self.assertIn('read only', result['error'])
        self.assertEqual(self.partner.name, 'MCP Test Partner')

    def test_model_permissions(self):
        # country: read only
        error, data, _info, _result = self.call('search_records', {'model': 'res.country', 'limit': 1})
        self.assertFalse(error)
        self.assertEqual(len(data['records']), 1)
        error, data, info, _result = self.call('create_records', {
            'model': 'res.country', 'records': [{'name': 'Nowhere', 'code': 'QQ'}]})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')
        self.assertFalse(self.env['res.country'].search([('code', '=', 'QQ')]))
        # a model that is not listed cannot be read
        error, _data, info, _result = self.call('search_records', {'model': 'res.currency'})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')
        # partner: create, write, delete
        error, data, _info, _result = self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'Created by AI'}]})
        self.assertFalse(error)
        new = self.env['res.partner'].browse(data['created'][0]['id'])
        self.assertEqual(new.name, 'Created by AI')
        error, _data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [new.id], 'values': {'phone': '+32 1'}})
        self.assertFalse(error)
        self.assertEqual(new.phone, '+32 1')
        self.partner_access.perm_unlink = False
        error, _data, info, _result = self.call('delete_records', {'model': 'res.partner', 'record_ids': [new.id]})
        self.assertTrue(error)
        self.assertTrue(new.exists())
        self.partner_access.perm_unlink = True
        error, _data, _info, _result = self.call('delete_records', {'model': 'res.partner', 'record_ids': [new.id]})
        self.assertFalse(error)
        self.assertFalse(new.exists())

    def test_user_rights_apply(self):
        """MCP permissions never give more than the user's own rights."""
        self.env['om.mcp.model.access'].sudo().create({
            'model_id': self.env.ref('base.model_res_groups').id, 'perm_write': True})
        error, _data, info, _result = self.call('update_records', {
            'model': 'res.groups', 'record_ids': [self.env.ref('base.group_user').id], 'values': {'comment': 'x'}})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')

    def test_tools(self):
        error, data, _info, _result = self.call('find_models', {'query': 'partner'})
        self.assertFalse(error)
        self.assertIn('res.partner', [item['model'] for item in data['models']])
        error, data, _info, _result = self.call('model_fields', {'model': 'res.partner'})
        self.assertIn('email', [item['name'] for item in data['fields']])
        error, data, _info, _result = self.call('read_record', {
            'model': 'res.partner', 'record_id': self.partner.id, 'fields': ['email']})
        self.assertEqual(data['email'], 'mcp@example.com')
        error, data, _info, _result = self.call('count_records', {
            'model': 'res.partner', 'filters': [{'field': 'id', 'operator': '=', 'value': self.partner.id}]})
        self.assertEqual(data['count'], 1)
        error, data, _info, _result = self.call('aggregate_records', {
            'model': 'res.partner', 'filters': [{'field': 'id', 'operator': '=', 'value': self.partner.id}],
            'aggregates': ['id:count']})
        self.assertFalse(error)
        error, data, _info, _result = self.call('current_user')
        self.assertEqual(data['user']['login'], 'mcp_user')
        error, data, _info, _result = self.call('post_message', {
            'model': 'res.partner', 'record_id': self.partner.id, 'body': 'Hello from AI'})
        self.assertFalse(error)
        self.assertIn('Hello from AI', str(self.env['mail.message'].browse(data['message_id']).body))
        error, data, _info, _result = self.call('upload_attachment', {
            'model': 'res.partner', 'record_id': self.partner.id, 'name': 'note.txt',
            'data': base64.b64encode(b'hello world').decode()})
        self.assertFalse(error)
        error, data, _info, _result = self.call('list_attachments', {
            'model': 'res.partner', 'record_id': self.partner.id})
        self.assertEqual(data['attachments'][0]['name'], 'note.txt')
        self.assertTrue(data['attachments'][0]['uri'].startswith('odoo://attachment/'))
        # bad arguments are tool errors, not crashes
        error, data, info, _result = self.call('search_records', {'model': 'res.partner', 'wrong': 1})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'tool_error')
        self.assertIn('Unknown arguments: wrong', data)
        error, data, info, _result = self.call('search_records', {})
        self.assertIn('Missing arguments: model', data)

    def test_batch_limit(self):
        self._param('om_ai_mcp.batch_limit', 2)
        error, data, _info, _result = self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'A'}, {'name': 'B'}, {'name': 'C'}]})
        self.assertTrue(error)
        self.assertIn('At most 2', data)

    def test_company_and_model_of_tools(self):
        tool = self.env.ref('om_ai.tool_find_models')
        other = self.env['res.company'].create({'name': 'Other MCP Company'})
        tool.mcp_company_ids = other
        self.assertNotIn('find_models', self.tool_names())
        tool.mcp_company_ids = self.mcp_user.company_id
        self.assertIn('find_models', self.tool_names())
        tool.mcp_requires_model = 'no.such.model'
        self.assertNotIn('find_models', self.tool_names())

    # ------------------------------------------------------------------
    # Safer reads
    # ------------------------------------------------------------------
    def test_secret_fields_left_out(self):
        error, data, _info, _result = self.call('model_fields', {'model': 'res.partner'})
        names = [item['name'] for item in data['fields']]
        self.assertIn('email', names)
        secret = [name for name in self.env['res.partner']._fields if 'token' in name]
        if secret:
            self.assertFalse(set(secret) & set(names))
            error, data, _info, _result = self.call('search_records', {
                'model': 'res.partner', 'filters': [{'field': secret[0], 'operator': '!=', 'value': False}]})
            self.assertTrue(error)
        # as a superuser, to see fields kept for administrators
        Client = self.env['om.mcp.oauth.client']
        self.assertIn('secret_hash', self.env['om.ai.tool']._ai_fields_info(Client))
        Tool = self.env['om.ai.tool'].with_context(om_mcp_key_id=self.key_id)
        self.assertNotIn('secret_hash', Tool._ai_fields_info(Client))
        self.assertIn('client_id', Tool._ai_fields_info(Client))
        self.env['om.mcp.model.access'].create({
            'model_id': self.env.ref('om_ai_mcp.model_om_mcp_oauth_client').id, 'allow_secret_fields': True})
        self.assertIn('secret_hash', Tool._ai_fields_info(Client))

    def test_signup_url_left_out(self):
        if 'signup_url' not in self.env['res.partner']._fields:
            self.skipTest('no signup_url field')
        error, data, _info, _result = self.call('model_fields', {'model': 'res.partner'})
        self.assertNotIn('signup_url', [item['name'] for item in data['fields']])
        tokens = self._signup_tokens()
        error, data, _info, _result = self.call('read_record', {
            'model': 'res.partner', 'record_id': self.partner.id, 'fields': ['name', 'signup_url']})
        self.assertNotIn('signup_url', data if isinstance(data, dict) else {})
        self.assertEqual(self._signup_tokens(), tokens)

    def _signup_tokens(self):
        self.env.flush_all()
        self.env.cr.execute('SELECT count(*) FROM res_partner WHERE signup_token IS NOT NULL')
        return self.env.cr.fetchone()[0]

    def test_long_text_cut(self):
        self.partner.comment = '<p>%s</p>' % ('x' * 5000)
        self._param('om_ai_mcp.text_limit', 300)
        error, data, _info, _result = self.call('search_records', {
            'model': 'res.partner', 'filters': [{'field': 'id', 'operator': '=', 'value': self.partner.id}],
            'fields': ['comment']})
        row = data['records'][0]
        self.assertEqual(len(row['comment']), 300)
        self.assertEqual(row['truncated_fields'], ['comment'])
        # read_record returns the named fields in full
        error, data, _info, _result = self.call('read_record', {
            'model': 'res.partner', 'record_id': self.partner.id, 'fields': ['comment']})
        self.assertGreater(len(data['comment']), 5000)
        self.assertNotIn('truncated_fields', data)

    def test_clean_error(self):
        self.assertEqual(clean_error(ValueError('Bad value\nDETAIL: Key (id)=(1) already exists.')), 'Bad value')
        self.assertEqual(clean_error('Oops Traceback (most recent call last):\n  File "x.py"'), 'Oops')
        self.assertEqual(clean_error(ValueError()), 'Error')

    def test_failing_call_rolls_back(self):
        """A server action that writes, then fails, leaves nothing behind."""
        action = self.env['ir.actions.server'].create({
            'name': 'Write then fail', 'model_id': self.env.ref('base.model_res_partner').id, 'state': 'code',
            'code': "records.write({'name': 'Half done'})\nraise UserError('Stop here')",
        })
        self.env['om.ai.tool'].create({
            'name': 'Write then fail', 'code': 'write_then_fail', 'method': '_ai_tool_server_action',
            'read_only': False, 'server_action_id': action.id, 'description': 'test',
        })
        error, data, info, _result = self.call('write_then_fail', {'record_ids': [self.partner.id]})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'tool_error')
        self.assertEqual(data, 'Stop here')
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.name, 'MCP Test Partner')

    # ------------------------------------------------------------------
    # Dry run
    # ------------------------------------------------------------------
    def test_dry_run(self):
        names = self.env['res.partner'].search_count([('name', '=', 'Dry Partner')])
        error, data, info, _result = self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'Dry Partner', 'email': 'dry@example.com'}],
            'dry_run': True})
        self.assertFalse(error, data)
        self.assertTrue(data['dry_run'])
        self.assertEqual(data['would_create'][0]['email'], 'dry@example.com')
        self.assertEqual(info['target'], 'dry run')
        self.assertEqual(self.env['res.partner'].search_count([('name', '=', 'Dry Partner')]), names)
        error, data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'email': 'new@example.com'},
            'dry_run': True})
        self.assertFalse(error, data)
        self.assertEqual(data['would_update'][0]['changes']['email'],
                         {'old': 'mcp@example.com', 'new': 'new@example.com'})
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.email, 'mcp@example.com')
        error, data, _info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'dry_run': True})
        self.assertFalse(error, data)
        self.assertEqual(data['would_delete'][0]['id'], self.partner.id)
        self.assertTrue(self.partner.exists())
        # a dry run of an impossible change reports the error
        error, data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'nope': 1}, 'dry_run': True})
        self.assertTrue(error)
        # dry_run is only known by the record tools
        error, data, _info, _result = self.call('post_message', {
            'model': 'res.partner', 'record_id': self.partner.id, 'body': 'x', 'dry_run': True})
        self.assertTrue(error)
        self.assertIn('Unknown arguments: dry_run', data)

    # ------------------------------------------------------------------
    # Business methods
    # ------------------------------------------------------------------
    def test_call_model_method(self):
        error, data, info, _result = self.call('call_model_method', {
            'model': 'res.partner', 'method': 'address_get', 'record_ids': [self.partner.id]})
        self.assertFalse(error, data)
        self.assertEqual(data['result']['contact'], self.partner.id)
        # not in the list
        error, data, info, _result = self.call('call_model_method', {
            'model': 'res.partner', 'method': 'action_unarchive', 'record_ids': [self.partner.id]})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')
        # a write method needs the write permission too
        self.partner_access.perm_write = False
        error, data, info, _result = self.call('call_model_method', {
            'model': 'res.partner', 'method': 'action_archive', 'record_ids': [self.partner.id]})
        self.assertTrue(error)
        self.assertTrue(self.partner.active)
        self.partner_access.perm_write = True
        error, data, info, _result = self.call('call_model_method', {
            'model': 'res.partner', 'method': 'action_archive', 'record_ids': [self.partner.id]})
        self.assertFalse(error, data)
        self.assertFalse(self.partner.active)
        # no business method once the permission has no method
        self.partner_access.allowed_methods = False
        self.assertNotIn('call_model_method', self.tool_names())

    def test_call_model_method_bad_arguments(self):
        for kwargs in ('x', ['x'], {'context': 'x'}, {'context': {'lang': 'fr_FR'}, 'kwargs': 'x'}):
            error, data, info, _result = self.call('call_model_method', {
                'model': 'res.partner', 'method': 'address_get', 'record_ids': [self.partner.id], 'kwargs': kwargs})
            self.assertTrue(error, kwargs)
            self.assertNotEqual(info.get('status'), 'error', (kwargs, data))
        error, data, info, _result = self.call('call_model_method', {
            'model': 'res.partner', 'method': 'address_get', 'record_ids': [self.partner.id], 'args': 'x'})
        self.assertIn('args must be a list', data)

    def test_call_model_method_forbidden(self):
        Tool = self.env['om.ai.tool'].with_user(self.mcp_user).with_context(om_mcp_key_id=self.key_id)
        for name in ('write', 'unlink', 'sudo', '_compute_display_name', 'search_read', 'with_user', 'create'):
            # the list may not even hold them
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.partner_access.allowed_methods = name
                self.partner_access.flush_recordset()
            with self.assertRaises(AccessError):
                Tool._mcp_public_method(self.env['res.partner'], name)
        # a listed method must exist
        self.partner_access.allowed_methods = 'address_get, no_such_method'
        with self.assertRaises(AccessError):
            Tool._mcp_public_method(self.env['res.partner'], 'no_such_method')
        self.assertEqual(Tool._mcp_public_method(self.env['res.partner'], 'address_get'), 'address_get')
        # refused even when the list holds them (written around the check)
        self.env.cr.execute("UPDATE om_mcp_model_access SET allowed_methods = 'write, unlink, sudo' WHERE id = %s",
                            [self.partner_access.id])
        self.partner_access.invalidate_recordset()
        for name in ('write', 'unlink', 'sudo'):
            with self.assertRaises(AccessError):
                Tool._mcp_public_method(self.env['res.partner'], name)

    def test_call_model_method_read_only_hidden(self):
        error, data, info, _result = self.call('call_model_method', {
            'model': 'res.partner', 'method': 'address_get', 'record_ids': [self.partner.id]}, read_only=True)
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------
    def test_approval_delete(self):
        self.assertNotIn('approval_status', self.tool_names())
        self._param('om_ai_mcp.approval_delete', True)
        self.assertIn('approval_status', self.tool_names())
        error, data, info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id]})
        self.assertFalse(error, data)
        self.assertEqual(info['status'], 'pending')
        self.assertEqual(data['status'], 'pending_approval')
        self.assertTrue(self.partner.exists())
        approval = self.env['om.mcp.approval'].browse(data['approval_id'])
        self.assertEqual(approval.user_id, self.mcp_user)
        self.assertEqual(approval.state, 'pending')
        error, status, _info, _result = self.call('approval_status', {'approval_id': approval.id})
        self.assertEqual(status['state'], 'pending')
        # only AI administrators decide, even when the access rights would let a user write
        with self.assertRaises(AccessError):
            approval.with_user(self.mcp_user).action_approve()
        with self.assertRaises(AccessError):
            approval.with_user(self.mcp_user).sudo().action_approve()
        self.assertEqual(approval.state, 'pending')
        approval.with_user(self.manager).action_approve()
        self.assertEqual(approval.state, 'done', approval.result)
        self.assertFalse(self.partner.exists())
        error, status, _info, _result = self.call('approval_status', {'approval_id': approval.id})
        self.assertEqual(status['state'], 'done')
        self.assertEqual(status['result']['deleted'][0]['id'], self.partner.id)

    def test_approval_batch_and_refuse(self):
        self._param('om_ai_mcp.approval_batch', 1)
        other = self.env['res.partner'].create({'name': 'Other'})
        error, data, info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id, other.id], 'values': {'phone': '1'}})
        self.assertEqual(data['status'], 'pending_approval')
        self.assertFalse(self.partner.phone)
        approval = self.env['om.mcp.approval'].browse(data['approval_id'])
        self.assertEqual((approval.reason, approval.record_count), ('batch', 2))
        approval.with_user(self.manager).action_refuse()
        self.assertEqual(approval.state, 'refused')
        approval.with_user(self.manager).action_approve()
        self.assertFalse(self.partner.phone)
        # one record does not wait
        error, data, info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'phone': '2'}})
        self.assertNotIn('status', info)
        self.assertEqual(self.partner.phone, '2')
        # a call the user may not make is refused at once, without a request
        error, data, info, _result = self.call('update_records', {
            'model': 'res.country', 'record_ids': [1, 2], 'values': {'name': 'x'}})
        self.assertEqual(info['status'], 'denied')

    def test_approval_fails_when_user_lost_access(self):
        self._param('om_ai_mcp.approval_delete', True)
        error, data, _info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id]})
        approval = self.env['om.mcp.approval'].browse(data['approval_id'])
        self.mcp_user.groups_id -= self.env.ref('om_ai_mcp.group_mcp_user')
        approval.with_user(self.manager).action_approve()
        self.assertEqual(approval.state, 'failed')
        self.assertTrue(self.partner.exists())

    # ------------------------------------------------------------------
    # Resources and prompts
    # ------------------------------------------------------------------
    def test_resources(self):
        result, _info = self.dispatch('resources/list', {})
        uris = [item['uri'] for item in result['resources']]
        self.assertIn('odoo://context', uris)
        self.assertIn('odoo://model/res.partner', uris)
        self.assertNotIn('odoo://model/res.currency', uris)
        result, _info = self.dispatch('resources/templates/list', {})
        self.assertEqual(len(result['resourceTemplates']), 5)

        def read(uri):
            result, _info = self.dispatch('resources/read', {'uri': uri})
            return result['contents'][0]

        self.assertEqual(json.loads(read('odoo://context')['text'])['user']['login'], 'mcp_user')
        models = json.loads(read('odoo://models')['text'])['models']
        partner = next(item for item in models if item['model'] == 'res.partner')
        self.assertEqual(partner['methods'], ['address_get', 'action_archive'])
        self.assertIn('email', read('odoo://model/res.partner')['text'])
        record = json.loads(read('odoo://record/res.partner/%s' % self.partner.id)['text'])
        self.assertEqual(record['record']['email'], 'mcp@example.com')
        self.assertFalse([name for name in record['record'] if 'token' in name])
        reports = json.loads(read('odoo://reports/res.partner')['text'])
        self.assertEqual(reports['model'], 'res.partner')
        with self.assertRaises(McpError):
            read('odoo://record/res.currency/1')
        with self.assertRaises(McpError):
            read('odoo://nothing')
        attachment = self.env['ir.attachment'].create({
            'name': 'a.txt', 'raw': b'resource text', 'res_model': 'res.partner', 'res_id': self.partner.id})
        content = read('odoo://attachment/%s' % attachment.id)
        self.assertEqual(content['text'], 'resource text')

    def test_report_resource(self):
        self.env['ir.ui.view'].create({
            'name': 'mcp_test_report', 'type': 'qweb', 'key': 'om_ai_mcp.mcp_test_report',
            'arch': '<t t-name="om_ai_mcp.mcp_test_report"><t t-foreach="docs" t-as="o"><p t-out="o.name"/></t></t>',
        })
        report = self.env['ir.actions.report'].create({
            'name': 'MCP test', 'model': 'res.partner', 'report_type': 'qweb-pdf',
            'report_name': 'om_ai_mcp.mcp_test_report'})
        reports = self.dispatch('resources/read', {'uri': 'odoo://reports/res.partner'})[0]
        self.assertIn('om_ai_mcp.mcp_test_report', reports['contents'][0]['text'])
        result, _info = self.dispatch('resources/read', {
            'uri': 'odoo://report/om_ai_mcp.mcp_test_report/%s' % self.partner.id})
        content = result['contents'][0]
        self.assertIn(b'MCP Test Partner', base64.b64decode(content['blob']))
        # reports of a group the user is not in are not offered
        report.groups_id = self.env.ref('base.group_system')
        with self.assertRaises(McpError):
            self.dispatch('resources/read', {'uri': 'odoo://report/om_ai_mcp.mcp_test_report/%s' % self.partner.id})

    def test_prompts(self):
        self.env['om.ai.prompt'].create({
            'name': 'Test prompt', 'code': 'test_prompt', 'mcp_available': True,
            'user_template': 'Tell me about {{ customer }}.', 'system_prompt': 'Be short.'})
        self.env['om.ai.prompt'].create({
            'name': 'Missing app', 'code': 'missing_app', 'mcp_available': True,
            'mcp_requires_model': 'no.such.model', 'user_template': 'x'})
        result, _info = self.dispatch('prompts/list', {})
        prompts = {item['name']: item for item in result['prompts']}
        self.assertEqual(prompts['test_prompt']['arguments'], [{'name': 'customer', 'required': True}])
        self.assertIn('customer_summary', prompts)
        self.assertNotIn('missing_app', prompts)
        result, _info = self.dispatch('prompts/get', {'name': 'test_prompt', 'arguments': {'customer': 'Azure'}})
        self.assertEqual(result['messages'][0]['content']['text'], 'Be short.\n\nTell me about Azure.')
        with self.assertRaises(McpError):
            self.dispatch('prompts/get', {'name': 'test_prompt'})
        with self.assertRaises(McpError):
            self.dispatch('prompts/get', {'name': 'missing_app'})

    # ------------------------------------------------------------------
    # Admin
    # ------------------------------------------------------------------
    def test_access_wizard(self):
        # choosing models needs the access rights administration
        self.manager.groups_id |= self.env.ref('base.group_erp_manager')
        models = self.env['ir.model'].search([('model', 'in', ('res.partner.category', 'res.partner.bank'))])
        wizard = self.env['om.mcp.model.access.wizard'].with_user(self.manager).create({
            'model_ids': [(6, 0, models.ids)], 'perm_write': True})
        offered = self.env['ir.model'].search(wizard._domain_model_ids())
        self.assertIn(self.env.ref('base.model_res_partner'), offered)
        self.assertFalse(offered.filtered(lambda model: model.model.startswith(('ir.', 'base.', 'res.users.apikeys'))))
        wizard.action_apply()
        Access = self.env['om.mcp.model.access']
        listed = Access.search([]).mapped('model')
        self.assertIn('res.partner.category', listed)
        self.assertIn('res.partner.bank', listed)
        self.assertNotIn('ir.cron', listed)
        self.assertTrue(Access.search([('model', '=', 'res.partner.bank')]).perm_write)
        # listed models are left alone unless asked
        self.env['om.mcp.model.access.wizard'].with_user(self.manager).create({
            'model_ids': [(6, 0, self.env.ref('base.model_res_partner').ids)]}).action_apply()
        self.assertTrue(self.partner_access.perm_unlink)
        self.env['om.mcp.model.access.wizard'].with_user(self.manager).create({
            'model_ids': [(6, 0, self.env.ref('base.model_res_partner').ids)], 'update_existing': True,
        }).action_apply()
        self.assertFalse(self.partner_access.perm_unlink)

    def test_bulk_oauth_actions(self):
        Client = self.env['om.mcp.oauth.client']
        clients = Client.create([{'name': 'App %s' % index, 'state': 'pending',
                                  'redirect_uris': 'https://app%s.example.com/cb' % index} for index in range(2)])
        self.env.ref('om_ai_mcp.om_mcp_oauth_client_action_approve').with_user(self.manager).with_context(
            active_model=Client._name, active_ids=clients.ids).run()
        self.assertEqual(set(clients.mapped('state')), {'approved'})
        grants = self.env['om.mcp.oauth.grant'].create([{
            'client_id': client.id, 'user_id': self.mcp_user.id, 'resource': 'http://localhost/mcp'}
            for client in clients])
        self.env.ref('om_ai_mcp.om_mcp_oauth_grant_action_revoke').with_user(self.manager).with_context(
            active_model=grants._name, active_ids=grants.ids).run()
        self.assertFalse(any(grants.mapped('active')))
        self.env.ref('om_ai_mcp.om_mcp_oauth_client_action_block').with_user(self.manager).with_context(
            active_model=Client._name, active_ids=clients.ids).run()
        self.assertEqual(set(clients.mapped('state')), {'blocked'})

    def test_connect_page(self):
        wizard = self.env['om.mcp.connect'].with_user(self.mcp_user).create({})
        self.assertIn('ChatGPT', wizard.examples)
        self.assertIn('Copilot Studio', wizard.examples)
        wizard.action_test_connection()
        self.assertIn('The MCP server is on.', wizard.test_result)
        self.assertIn('Models open to AI apps: 2.', wizard.test_result)
        self.assertIn('search_records', wizard.test_result)
        self._param('om_ai_mcp.enabled', False)
        wizard.action_test_connection()
        self.assertIn('The MCP server is off', wizard.test_result)
