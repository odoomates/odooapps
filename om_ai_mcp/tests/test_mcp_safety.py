import base64
import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.om_ai.models.om_ai_tool import MAX_TEXT_CHARS
from odoo.addons.om_ai_mcp.models.om_mcp_server import McpError, clean_error

from .common import McpCommon


@tagged('post_install', '-at_install')
class TestMcpSafety(McpCommon, TransactionCase):
    """Approvals, dry runs, secret fields, error cleaning, limits, companies,
    files, resources and prompts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def read_resource(self, uri, **kwargs):
        result, _info = self.dispatch('resources/read', {'uri': uri}, **kwargs)
        return result['contents'][0]

    def request_delete(self):
        self._param('om_ai_mcp.approval_delete', True)
        error, data, _info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id]})
        self.assertFalse(error, data)
        return self.env['om.mcp.approval'].browse(data['approval_id'])

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------
    def test_approval_fails_when_key_deleted(self):
        approval = self.request_delete()
        self.env['res.users.apikeys'].sudo().browse(self.key_id).unlink()
        approval.with_user(self.manager).action_approve()
        self.assertEqual(approval.state, 'failed')
        self.assertIn('key was deleted', approval.result)
        self.assertTrue(self.partner.exists())

    def test_approval_fails_when_app_disconnected(self):
        client = self.env['om.mcp.oauth.client'].create({'name': 'App', 'redirect_uris': 'https://a.example.com/cb'})
        grant = self.env['om.mcp.oauth.grant'].create({
            'client_id': client.id, 'user_id': self.mcp_user.id, 'resource': 'http://localhost/mcp'})
        self._param('om_ai_mcp.approval_delete', True)
        Tool = self.env['om.ai.tool'].with_user(self.mcp_user).with_context(
            om_mcp_key_id=False, om_mcp_grant_id=grant.id, om_mcp_read_only=False)
        status, data = Tool.browse(self.env.ref('om_ai.tool_delete_records').id)._mcp_execute({
            'model': 'res.partner', 'record_ids': [self.partner.id]})
        self.assertEqual(status, 'pending')
        approval = self.env['om.mcp.approval'].browse(data['approval_id'])
        self.assertEqual(approval.grant_id, grant)
        grant._revoke()
        approval.with_user(self.manager).action_approve()
        self.assertEqual(approval.state, 'failed')
        self.assertTrue(self.partner.exists())

    def test_approval_fails_when_tool_archived(self):
        approval = self.request_delete()
        self.env.ref('om_ai.tool_delete_records').active = False
        approval.with_user(self.manager).action_approve()
        self.assertEqual(approval.state, 'failed')
        self.assertTrue(self.partner.exists())

    def test_approval_runs_as_the_user(self):
        self._param('om_ai_mcp.approval_batch', 1)
        other = self.env['res.partner'].create({'name': 'Second'})
        error, data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id, other.id], 'values': {'phone': '777'}})
        approval = self.env['om.mcp.approval'].browse(data['approval_id'])
        approval.with_user(self.manager).action_approve()
        self.assertEqual(approval.state, 'done', approval.result)
        self.assertEqual(self.partner.phone, '777')
        self.assertEqual(self.partner.write_uid, self.mcp_user)
        self.assertEqual(approval.decided_by, self.manager)
        log = self.env['om.mcp.log'].search([('target', '=', approval.name)])
        self.assertEqual((log.user_id, log.status), (self.mcp_user, 'success'))

    def test_approval_runs_once(self):
        approval = self.request_delete()
        approval.with_user(self.manager).action_approve()
        approval.with_user(self.manager).action_approve()
        self.assertEqual(self.env['om.mcp.log'].search_count([('target', '=', approval.name)]), 1)
        approval.with_user(self.manager).action_refuse()
        self.assertEqual(approval.state, 'done')

    def test_approval_refused_by_users(self):
        approval = self.request_delete()
        with self.assertRaises(AccessError):
            approval.with_user(self.mcp_user).action_refuse()
        self.assertEqual(approval.state, 'pending')

    def test_approval_status_of_another_user(self):
        approval = self.request_delete()
        other = new_test_user(self.env, login='mcp_other', groups='base.group_user,om_ai_mcp.group_mcp_user')
        error, _data, info, _result = self.call('approval_status', {'approval_id': approval.id}, user=other)
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')

    def test_approval_status_unknown(self):
        self._param('om_ai_mcp.approval_delete', True)
        error, data, _info, _result = self.call('approval_status', {'approval_id': 999999})
        self.assertTrue(error)
        self.assertIn('not found', data)

    def test_dry_run_skips_approval(self):
        self._param('om_ai_mcp.approval_delete', True)
        error, data, _info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'dry_run': True})
        self.assertFalse(error, data)
        self.assertEqual(data['would_delete'][0]['id'], self.partner.id)
        self.assertFalse(self.env['om.mcp.approval'].search([('user_id', '=', self.mcp_user.id)]))
        self.assertTrue(self.partner.exists())

    def test_batch_under_limit_does_not_wait(self):
        self._param('om_ai_mcp.approval_batch', 5)
        error, data, info, _result = self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'B1'}, {'name': 'B2'}]})
        self.assertFalse(error, data)
        self.assertNotEqual(info.get('status'), 'pending')
        self.assertEqual(len(data['created']), 2)

    # ------------------------------------------------------------------
    # Dry run of each write tool
    # ------------------------------------------------------------------
    def test_dry_run_create_many(self):
        before = self.env['res.partner'].search_count([])
        error, data, _info, _result = self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'D1'}, {'name': 'D2'}], 'dry_run': True})
        self.assertFalse(error, data)
        self.assertEqual([row['name'] for row in data['would_create']], ['D1', 'D2'])
        self.assertFalse(any(row['id'] for row in data['would_create']))
        self.assertEqual(self.env['res.partner'].search_count([]), before)

    def test_dry_run_create_respects_batch_limit(self):
        self._param('om_ai_mcp.batch_limit', 1)
        self.assertTrue(self.call('create_records', {
            'model': 'res.partner', 'records': [{'name': 'D1'}, {'name': 'D2'}], 'dry_run': True})[0])

    def test_dry_run_update_keeps_chatter(self):
        messages = len(self.partner.message_ids)
        error, data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'Renamed'},
            'dry_run': True})
        self.assertFalse(error, data)
        self.assertEqual(data['would_update'][0]['changes']['name']['new'], 'Renamed')
        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.name, 'MCP Test Partner')
        self.assertEqual(len(self.partner.message_ids), messages)

    def test_dry_run_update_needs_permission(self):
        self.partner_access.perm_write = False
        error, _data, info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'X'}, 'dry_run': True})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')

    def test_dry_run_delete_needs_permission(self):
        self.partner_access.perm_unlink = False
        error, _data, info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'dry_run': True})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')

    def test_dry_run_false_writes(self):
        error, data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'phone': '12'}, 'dry_run': False})
        self.assertFalse(error, data)
        self.assertEqual(self.partner.phone, '12')

    # ------------------------------------------------------------------
    # Secret fields
    # ------------------------------------------------------------------
    def allow_users(self, **values):
        return self.env['om.mcp.model.access'].create(dict(values, model_id=self.env.ref('base.model_res_users').id))

    def test_secret_fields_left_out_of_users(self):
        self.allow_users()
        error, data, _info, _result = self.call('model_fields', {'model': 'res.users'})
        names = {item['name'] for item in data['fields']}
        self.assertIn('login', names)
        self.assertFalse({'password', 'api_key_ids'} & names)

    def test_secret_field_cannot_be_read_by_name(self):
        self.allow_users()
        error, data, _info, _result = self.call('read_record', {
            'model': 'res.users', 'record_id': self.mcp_user.id, 'fields': ['login', 'api_key_ids']})
        self.assertNotIn('api_key_ids', data if isinstance(data, dict) else {})

    def test_secret_fields_allowed_per_model(self):
        self.allow_users(allow_secret_fields=True)
        error, data, _info, _result = self.call('model_fields', {'model': 'res.users'})
        self.assertIn('api_key_ids', {item['name'] for item in data['fields']})
        Tool = self.env['om.ai.tool'].with_context(om_mcp_key_id=self.key_id)
        self.assertNotIn('secret_hash', Tool._ai_fields_info(self.env['om.mcp.oauth.client']))

    def test_secret_fields_left_out_of_record_resource(self):
        self.allow_users()
        record = json.loads(self.read_resource('odoo://record/res.users/%s' % self.mcp_user.id)['text'])['record']
        self.assertIn('login', record)
        self.assertFalse([name for name in record if 'api_key' in name or 'password' in name])

    def test_secret_fields_not_filtered_outside_mcp(self):
        Tool = self.env['om.ai.tool']
        self.assertIn('api_key_ids', Tool._ai_fields_info(self.env['res.users']))

    # ------------------------------------------------------------------
    # Clean errors
    # ------------------------------------------------------------------
    def test_clean_error_hint_and_context(self):
        self.assertEqual(clean_error('Wrong\nHINT: use another value'), 'Wrong')
        self.assertEqual(clean_error('Wrong\nCONTEXT: SQL function'), 'Wrong')
        self.assertEqual(clean_error('Bad query SQL: SELECT 1'), 'Bad query')

    def test_clean_error_is_capped(self):
        self.assertEqual(len(clean_error('x' * 5000)), 1000)

    def test_integrity_error_is_clean(self):
        self.env['om.mcp.model.access'].create({
            'model_id': self.env.ref('base.model_res_partner_category').id, 'perm_create': True})
        self.env['res.partner.category'].create({'name': 'Unique MCP tag'})
        self.env.cr.execute("CREATE UNIQUE INDEX mcp_test_tag_name ON res_partner_category ((name->>'en_US'))")
        with mute_logger('odoo.sql_db'):
            error, data, info, _result = self.call('create_records', {
                'model': 'res.partner.category', 'records': [{'name': 'Unique MCP tag'}]})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'tool_error')
        self.assertNotIn('DETAIL', str(data))
        self.assertEqual(self.env['res.partner.category'].search_count([('name', '=', 'Unique MCP tag')]), 1)

    # ------------------------------------------------------------------
    # Limits
    # ------------------------------------------------------------------
    def test_batch_limit_on_update(self):
        self._param('om_ai_mcp.batch_limit', 1)
        other = self.env['res.partner'].create({'name': 'Two'})
        error, data, _info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id, other.id], 'values': {'phone': '1'}})
        self.assertTrue(error)
        self.assertFalse(self.partner.phone)

    def test_batch_limit_on_delete(self):
        self._param('om_ai_mcp.batch_limit', 1)
        other = self.env['res.partner'].create({'name': 'Two'})
        error, _data, _info, _result = self.call('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id, other.id]})
        self.assertTrue(error)
        self.assertTrue(other.exists())

    def test_batch_limit_at_least_one(self):
        self._param('om_ai_mcp.batch_limit', 0)
        Tool = self.env['om.ai.tool'].with_context(om_mcp_key_id=self.key_id)
        self.assertEqual(Tool._ai_batch_limit(), 1)

    def test_rate_window_counts_recent_calls_only(self):
        Log = self.env['om.mcp.log']
        values = {'user_id': self.mcp_user.id, 'key_id': self.key_id, 'method': 'tools/list', 'status': 'success'}
        old = Log.create(dict(values))
        Log.create(dict(values))
        Log.create(dict(values, status='rate_limited'))
        old.date = fields.Datetime.now() - timedelta(seconds=120)
        self.assertEqual(Log._count_recent(self.key_id, 60), 1)
        self.assertEqual(Log._count_recent(self.key_id, 300), 2)

    def test_rate_window_per_app(self):
        client = self.env['om.mcp.oauth.client'].create({'name': 'App', 'redirect_uris': 'https://a.example.com/cb'})
        grant = self.env['om.mcp.oauth.grant'].create({
            'client_id': client.id, 'user_id': self.mcp_user.id, 'resource': 'http://localhost/mcp'})
        Log = self.env['om.mcp.log']
        Log.create({'user_id': self.mcp_user.id, 'grant_id': grant.id, 'method': 'ping', 'status': 'success'})
        self.assertEqual(Log._count_recent(False, 60, grant.id), 1)
        self.assertEqual(Log._count_recent(self.key_id, 60), 0)

    def test_log_cleanup_keeps_recent(self):
        Log = self.env['om.mcp.log']
        old = Log.create({'user_id': self.mcp_user.id, 'key_id': self.key_id, 'method': 'ping', 'status': 'success'})
        new = Log.create({'user_id': self.mcp_user.id, 'key_id': self.key_id, 'method': 'ping', 'status': 'success'})
        old.date = fields.Datetime.now() - timedelta(days=200)
        Log._cron_cleanup()
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------
    def test_instructions_name_other_companies(self):
        other = self.env['res.company'].create({'name': 'Second MCP Company'})
        self.mcp_user.company_ids |= other
        result, _info = self.dispatch('initialize', {'protocolVersion': '2025-06-18'})
        self.assertIn('Second MCP Company', result['instructions'])

    def test_records_of_other_companies_hidden(self):
        other = self.env['res.company'].create({'name': 'Closed Company'})
        hidden = self.env['res.partner'].create({'name': 'Closed Partner', 'company_id': other.id})
        error, data, _info, _result = self.call('search_records', {
            'model': 'res.partner', 'filters': [{'field': 'name', 'operator': '=', 'value': 'Closed Partner'}]})
        self.assertFalse(error, data)
        self.assertEqual(data['records'], [])
        error, _data, info, _result = self.call('update_records', {
            'model': 'res.partner', 'record_ids': [hidden.id], 'values': {'name': 'Open'}})
        self.assertTrue(error)
        self.assertEqual(hidden.name, 'Closed Partner')

    def test_approval_keeps_the_company(self):
        other = self.env['res.company'].create({'name': 'Approval Company'})
        self.mcp_user.company_ids |= other
        self._param('om_ai_mcp.approval_delete', True)
        Tool = self.env['om.ai.tool'].with_user(self.mcp_user).with_context(
            om_mcp_key_id=self.key_id, allowed_company_ids=[other.id])
        status, data = Tool.browse(self.env.ref('om_ai.tool_delete_records').id)._mcp_execute({
            'model': 'res.partner', 'record_ids': [self.partner.id]})
        self.assertEqual(status, 'pending')
        self.assertEqual(self.env['om.mcp.approval'].browse(data['approval_id']).company_id, other)

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------
    def attachment(self, **values):
        return self.env['ir.attachment'].create(dict({'res_model': 'res.partner', 'res_id': self.partner.id},
                                                     **values))

    def test_url_attachment_gives_its_url(self):
        attachment = self.attachment(name='site', type='url', url='https://www.example.com/file.pdf')
        error, data, _info, _result = self.call('read_attachment', {'attachment_id': attachment.id})
        self.assertFalse(error, data)
        self.assertEqual(data['url'], 'https://www.example.com/file.pdf')

    def test_large_image_gives_a_link(self):
        self._param('om_ai.tool_attachment_kb', 1)
        attachment = self.attachment(name='big.png', raw=b'\x89PNG' + b'0' * 3000, mimetype='image/png')
        error, data, _info, result = self.call('read_attachment', {'attachment_id': attachment.id})
        self.assertFalse(error, data)
        self.assertIn('/mcp/file/', data['url'])
        self.assertEqual(len(result['content']), 1)

    def test_long_text_file_cut_with_link(self):
        attachment = self.attachment(name='long.txt', raw=b'a' * (MAX_TEXT_CHARS + 10), mimetype='text/plain')
        error, data, _info, _result = self.call('read_attachment', {'attachment_id': attachment.id})
        self.assertFalse(error, data)
        self.assertTrue(data['truncated'])
        self.assertEqual(len(data['text']), MAX_TEXT_CHARS)
        self.assertIn('/mcp/file/', data['url'])

    def test_link_valid_one_hour_by_default(self):
        attachment = self.attachment(name='a.txt', raw=b'abc', mimetype='text/plain')
        error, data, _info, _result = self.call('read_attachment', {'attachment_id': attachment.id, 'format': 'link'})
        expires = int(data['url'].split('/mcp/file/')[1].split('/')[2])
        self.assertAlmostEqual(expires - fields.Datetime.now().timestamp(), 3600, delta=120)

    def test_list_attachments_needs_record_rights(self):
        other = self.env['res.company'].create({'name': 'Files Company'})
        hidden = self.env['res.partner'].create({'name': 'Files Hidden', 'company_id': other.id})
        error, _data, _info, _result = self.call('list_attachments', {'model': 'res.partner', 'record_id': hidden.id})
        self.assertTrue(error)

    # ------------------------------------------------------------------
    # Resources and prompts
    # ------------------------------------------------------------------
    def test_resource_record_missing(self):
        with self.assertRaises(McpError):
            self.read_resource('odoo://record/res.partner/999999999')

    def test_resource_read_needs_uri(self):
        with self.assertRaises(McpError):
            self.dispatch('resources/read', {})
        with self.assertRaises(McpError):
            self.dispatch('resources/read', {'uri': 'https://example.com'})

    def test_resource_model_fields(self):
        data = json.loads(self.read_resource('odoo://model/res.country')['text'])
        self.assertIn('code', [item['name'] for item in data['fields']])

    def test_resource_record_last_modified(self):
        content = self.read_resource('odoo://record/res.partner/%s' % self.partner.id)
        self.assertTrue(content['annotations']['lastModified'].endswith('Z'))

    def test_resource_unlinked_attachment_refused(self):
        attachment = self.env['ir.attachment'].with_user(self.mcp_user).create({'name': 'free.txt', 'raw': b'x'})
        with self.assertRaises(McpError):
            self.read_resource('odoo://attachment/%s' % attachment.id)

    def test_resource_attachment_cap(self):
        self._param('om_ai_mcp.resource_max_kb', 1)
        attachment = self.attachment(name='big.bin', raw=b'x' * 3000, mimetype='application/octet-stream')
        with self.assertRaises(McpError):
            self.read_resource('odoo://attachment/%s' % attachment.id)

    def test_resource_binary_attachment_as_blob(self):
        attachment = self.attachment(name='b.bin', raw=b'\x00\x01', mimetype='application/octet-stream')
        content = self.read_resource('odoo://attachment/%s' % attachment.id)
        self.assertEqual(base64.b64decode(content['blob']), b'\x00\x01')

    def test_resources_pages(self):
        Access = self.env['om.mcp.model.access']
        for model in self.env['ir.model'].search([('transient', '=', False), ('model', 'like', 'res.%')], limit=120):
            if not Access.search([('model_id', '=', model.id)]):
                Access.create({'model_id': model.id})
        result, _info = self.dispatch('resources/list', {})
        if 'nextCursor' not in result:
            self.skipTest('not enough readable models for a second page')
        self.assertEqual(len(result['resources']), 100)
        second, _info = self.dispatch('resources/list', {'cursor': result['nextCursor']})
        self.assertFalse({item['uri'] for item in second['resources']} & {item['uri'] for item in result['resources']})
        with self.assertRaises(McpError):
            self.dispatch('resources/list', {'cursor': 'not-a-cursor'})

    def test_resources_hide_unreadable_models(self):
        self.env['om.mcp.model.access'].create({'model_id': self.env.ref('om_ai_mcp.model_om_mcp_oauth_client').id})
        uris = [item['uri'] for item in self.dispatch('resources/list', {})[0]['resources']]
        self.assertIn('odoo://model/res.partner', uris)
        self.assertNotIn('odoo://model/om.mcp.oauth.client', uris)
        uris = [item['uri'] for item in self.dispatch('resources/list', {}, user=self.manager)[0]['resources']]
        self.assertIn('odoo://model/om.mcp.oauth.client', uris)

    def test_prompt_unknown(self):
        with self.assertRaises(McpError):
            self.dispatch('prompts/get', {'name': 'no_such_prompt'})

    def test_prompt_arguments_must_be_an_object(self):
        with self.assertRaises(McpError):
            self.dispatch('prompts/get', {'name': 'customer_summary', 'arguments': ['x']})

    def test_prompt_of_other_company_hidden(self):
        other = self.env['res.company'].create({'name': 'Prompt Company'})
        self.env['om.ai.prompt'].create({'name': 'Other', 'code': 'other_company_prompt', 'mcp_available': True,
                                         'company_id': other.id, 'user_template': 'x'})
        names = [item['name'] for item in self.dispatch('prompts/list', {})[0]['prompts']]
        self.assertNotIn('other_company_prompt', names)

    def test_ready_made_prompts_render(self):
        prompts = {item['name']: item for item in self.dispatch('prompts/list', {})[0]['prompts']}
        for name, model in (('customer_summary', 'res.partner'), ('overdue_invoices', 'account.move'),
                            ('stock_to_reorder', 'stock.warehouse.orderpoint'), ('sales_this_month', 'sale.order')):
            if model not in self.env:
                self.assertNotIn(name, prompts)
                continue
            arguments = {arg['name']: 'Azure Interior' for arg in prompts[name]['arguments']}
            result, _info = self.dispatch('prompts/get', {'name': name, 'arguments': arguments})
            self.assertTrue(result['messages'][0]['content']['text'])

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def test_session_end_by_user(self):
        session = self.env['om.mcp.session'].create({
            'token_hash': self.env['om.mcp.session']._hash('abc'), 'user_id': self.mcp_user.id,
            'key_id': self.key_id})
        session.with_user(self.manager).action_end()
        self.assertFalse(session.active)
