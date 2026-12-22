import base64

from odoo.tests import TransactionCase, tagged

from odoo.addons.om_ai_mcp.models.om_mcp_server import INVALID_PARAMS, METHOD_NOT_FOUND, McpError

from .common import McpCommon


@tagged('post_install', '-at_install')
class TestMcpArguments(McpCommon, TransactionCase):
    """Argument checks and rights of each tool: a wrong call is a tool error
    for the AI, never a crash, and changes nothing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()

    def assertToolError(self, tool, arguments, text, status='tool_error', **kwargs):
        error, data, info, _result = self.call(tool, arguments, **kwargs)
        self.assertTrue(error, data)
        self.assertEqual(info['status'], status)
        self.assertIn(text.lower(), str(data).lower())
        return data

    # ------------------------------------------------------------------
    # Missing and unknown arguments, per tool
    # ------------------------------------------------------------------
    def test_find_models_needs_query(self):
        self.assertToolError('find_models', {}, 'Missing arguments: query')

    def test_model_fields_needs_model(self):
        self.assertToolError('model_fields', {'models': 'res.partner'}, 'Missing arguments: model')

    def test_read_record_needs_model_and_id(self):
        self.assertToolError('read_record', {'model': 'res.partner'}, 'Missing arguments: record_id')

    def test_count_records_unknown_argument(self):
        self.assertToolError('count_records', {'model': 'res.partner', 'limit': 3}, 'Unknown arguments: limit')

    def test_aggregate_records_needs_model(self):
        self.assertToolError('aggregate_records', {'aggregates': ['id:count']}, 'Missing arguments: model')

    def test_list_attachments_needs_record(self):
        self.assertToolError('list_attachments', {'model': 'res.partner'}, 'Missing arguments: record_id')

    def test_read_attachment_needs_id_or_uri(self):
        self.assertToolError('read_attachment', {}, 'Give attachment_id or uri')

    def test_read_attachment_bad_uri(self):
        self.assertToolError('read_attachment', {'uri': 'odoo://record/res.partner/1'}, 'odoo://attachment/<id>')

    def test_read_attachment_unknown_format(self):
        attachment = self.env['ir.attachment'].create({
            'name': 'f.txt', 'raw': b'x', 'res_model': 'res.partner', 'res_id': self.partner.id})
        self.assertToolError('read_attachment', {'attachment_id': attachment.id, 'format': 'pdf'},
                             'format must be one of')

    def test_read_attachment_missing(self):
        self.assertToolError('read_attachment', {'attachment_id': 999999999}, 'not found')

    def test_create_records_needs_records(self):
        self.assertToolError('create_records', {'model': 'res.partner'}, 'Missing arguments: records')

    def test_update_records_needs_values(self):
        self.assertToolError('update_records', {'model': 'res.partner', 'record_ids': [self.partner.id]},
                             'Missing arguments: values')

    def test_update_records_values_must_be_an_object(self):
        self.assertToolError('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': ['name', 'X']}, '')
        self.assertEqual(self.partner.name, 'MCP Test Partner')

    def test_record_ids_must_be_ids(self):
        self.assertToolError('delete_records', {'model': 'res.partner', 'record_ids': ['abc']}, '')
        self.assertTrue(self.partner.exists())

    def test_delete_records_needs_ids(self):
        self.assertToolError('delete_records', {'model': 'res.partner'}, 'Missing arguments: record_ids')

    def test_post_message_needs_body(self):
        self.assertToolError('post_message', {'model': 'res.partner', 'record_id': self.partner.id},
                             'Missing arguments: body')

    def test_post_message_empty_body(self):
        count = len(self.partner.message_ids)
        self.assertToolError('post_message', {'model': 'res.partner', 'record_id': self.partner.id, 'body': '  '},
                             'The message is empty')
        self.assertEqual(len(self.partner.message_ids), count)

    def test_upload_attachment_needs_data(self):
        self.assertToolError('upload_attachment', {
            'model': 'res.partner', 'record_id': self.partner.id, 'name': 'a.txt'}, 'Missing arguments: data')

    def test_upload_attachment_bad_base64(self):
        self.assertToolError('upload_attachment', {
            'model': 'res.partner', 'record_id': self.partner.id, 'name': 'a.txt', 'data': '***'},
            'base64')

    def test_upload_attachment_cap(self):
        self._param('om_ai.tool_attachment_kb', 1)
        self.assertToolError('upload_attachment', {
            'model': 'res.partner', 'record_id': self.partner.id, 'name': 'big.bin',
            'data': base64.b64encode(b'x' * 3000).decode()}, 'larger than the limit')

    def test_call_model_method_needs_method(self):
        self.assertToolError('call_model_method', {'model': 'res.partner'}, 'Missing arguments: method')

    def test_call_model_method_args_must_be_a_list(self):
        self.assertToolError('call_model_method', {
            'model': 'res.partner', 'method': 'address_get', 'record_ids': [self.partner.id], 'args': 'x'},
            'args must be a list')

    def test_call_model_method_kwargs_must_be_an_object(self):
        self.assertToolError('call_model_method', {
            'model': 'res.partner', 'method': 'address_get', 'record_ids': [self.partner.id], 'kwargs': [1]},
            'kwargs must be an object')

    def test_approval_status_needs_id(self):
        self._param('om_ai_mcp.approval_delete', True)
        self.assertToolError('approval_status', {}, 'Missing arguments: approval_id')

    def test_read_record_missing_record(self):
        self.assertToolError('read_record', {'model': 'res.partner', 'record_id': 999999999}, 'not found')

    def test_search_unknown_model(self):
        error, _data, _info, _result = self.call('search_records', {'model': 'no.such.model'})
        self.assertTrue(error)

    def test_search_unknown_field_in_filter(self):
        self.assertToolError('search_records', {
            'model': 'res.partner', 'filters': [{'field': 'no_such_field', 'operator': '=', 'value': 1}]}, '')

    # ------------------------------------------------------------------
    # Protocol errors of tools/call
    # ------------------------------------------------------------------
    def test_tools_call_needs_a_name(self):
        with self.assertRaises(McpError) as caught:
            self.dispatch('tools/call', {'arguments': {}})
        self.assertEqual(caught.exception.code, INVALID_PARAMS)

    def test_tools_call_arguments_must_be_an_object(self):
        with self.assertRaises(McpError) as caught:
            self.dispatch('tools/call', {'name': 'find_models', 'arguments': ['partner']})
        self.assertEqual(caught.exception.code, INVALID_PARAMS)

    def test_params_must_be_an_object(self):
        with self.assertRaises(McpError) as caught:
            self.dispatch('tools/list', ['x'])
        self.assertEqual(caught.exception.code, INVALID_PARAMS)

    def test_unknown_tool(self):
        with self.assertRaises(McpError) as caught:
            self.dispatch('tools/call', {'name': 'no_such_tool', 'arguments': {}})
        self.assertEqual(caught.exception.status, 'denied')

    def test_unknown_method(self):
        with self.assertRaises(McpError) as caught:
            self.dispatch('tools/destroy', {})
        self.assertEqual(caught.exception.code, METHOD_NOT_FOUND)

    # ------------------------------------------------------------------
    # Read-only keys: each write tool is refused
    # ------------------------------------------------------------------
    def assertReadOnlyRefused(self, tool, arguments):
        error, data, info, _result = self.call(tool, arguments, read_only=True)
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')
        self.assertIn('read only', str(data))

    def test_read_only_create(self):
        self.assertReadOnlyRefused('create_records', {'model': 'res.partner', 'records': [{'name': 'RO'}]})
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'RO')]))

    def test_read_only_update(self):
        self.assertReadOnlyRefused('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'RO'}})
        self.assertEqual(self.partner.name, 'MCP Test Partner')

    def test_read_only_delete(self):
        self.assertReadOnlyRefused('delete_records', {'model': 'res.partner', 'record_ids': [self.partner.id]})
        self.assertTrue(self.partner.exists())

    def test_read_only_delete_dry_run(self):
        self.assertReadOnlyRefused('delete_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'dry_run': True})

    def test_read_only_post_message(self):
        count = len(self.partner.message_ids)
        self.assertReadOnlyRefused('post_message', {
            'model': 'res.partner', 'record_id': self.partner.id, 'body': 'Hi'})
        self.assertEqual(len(self.partner.message_ids), count)

    def test_read_only_upload_attachment(self):
        self.assertReadOnlyRefused('upload_attachment', {
            'model': 'res.partner', 'record_id': self.partner.id, 'name': 'a.txt',
            'data': base64.b64encode(b'hello').decode()})

    def test_read_only_tools_list_keeps_reads(self):
        names = self.tool_names(read_only=True)
        self.assertTrue({'find_models', 'model_fields', 'search_records', 'read_record', 'count_records',
                         'aggregate_records', 'current_user', 'list_attachments', 'read_attachment'} <= names)

    # ------------------------------------------------------------------
    # Model permissions: each write tool needs its own permission
    # ------------------------------------------------------------------
    def test_update_needs_write_permission(self):
        self.partner_access.perm_write = False
        self.assertToolError('update_records', {
            'model': 'res.partner', 'record_ids': [self.partner.id], 'values': {'name': 'No'}},
            'model permission', status='denied')
        self.assertEqual(self.partner.name, 'MCP Test Partner')

    def test_create_needs_create_permission(self):
        self.partner_access.perm_create = False
        self.assertToolError('create_records', {'model': 'res.partner', 'records': [{'name': 'No'}]},
                             'model permission', status='denied')

    def test_post_message_needs_write_permission(self):
        self.partner_access.perm_write = False
        self.assertToolError('post_message', {'model': 'res.partner', 'record_id': self.partner.id, 'body': 'Hi'},
                             'model permission', status='denied')

    def test_upload_needs_write_permission(self):
        self.partner_access.perm_write = False
        self.assertToolError('upload_attachment', {
            'model': 'res.partner', 'record_id': self.partner.id, 'name': 'a.txt',
            'data': base64.b64encode(b'hello').decode()}, 'model permission', status='denied')

    def test_method_needs_method_permission(self):
        self.partner_access.perm_method = False
        self.assertNotIn('call_model_method', self.tool_names())

    def test_read_only_model_cannot_be_deleted(self):
        country = self.env.ref('base.be')
        self.assertToolError('delete_records', {'model': 'res.country', 'record_ids': [country.id]},
                             'model permission', status='denied')
        self.assertTrue(country.exists())

    def test_archived_permission_closes_the_model(self):
        self.partner_access.active = False
        self.assertToolError('search_records', {'model': 'res.partner'}, 'model permission', status='denied')

    def test_listed_read_gives_no_write(self):
        self.assertNotIn('write', self.env['om.mcp.model.access']._get_permissions()['res.country'])
        self.assertTrue(self.env['om.mcp.model.access']._allows('res.country', 'read'))
        self.assertFalse(self.env['om.mcp.model.access']._allows('res.country', 'write'))
