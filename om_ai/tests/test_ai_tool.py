from unittest.mock import patch

from odoo import _
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_ai.models.om_ai_tool import MAX_FILTER_DEPTH, MAX_FILTER_LEAVES, MAX_OFFSET, OmAiTool


@tagged('post_install', '-at_install')
class TestAiTool(TransactionCase):
    """The tool registry: what the built-in tools let the AI read and change."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='ai_tool_user', groups='base.group_user,base.group_partner_manager,'
                                                                       'om_ai.group_ai_user')
        cls.Tool = cls.env['om.ai.tool'].with_user(cls.user)
        cls.tool = cls.Tool.browse()
        cls.partner = cls.env['res.partner'].create({'name': 'AI Tool Partner', 'email': 'tool@example.com'})

    def run_tool(self, code, **arguments):
        tool = self.Tool._get_available(codes=[code])
        self.assertTrue(tool, code)
        return tool._execute(arguments)

    def test_blocked_and_unknown_models(self):
        for name in ('ir.config_parameter', 'res.users.apikeys', 'no.model', 'base.language.install'):
            with self.assertRaises(Exception) as caught:
                self.Tool._ai_get_model(self.tool, name)
            self.assertIsInstance(caught.exception, (ValueError, AccessError))
        self.assertEqual(self.Tool._ai_get_model(self.tool, 'res.partner')._name, 'res.partner')
        with self.assertRaises(AccessError):
            self.Tool._ai_get_model(self.tool, 'res.groups', 'write')
        result = self.run_tool('search_records', model='ir.config_parameter')
        self.assertIn('error', result)

    def test_values(self):
        Partner = self.env['res.partner']
        country = self.env.ref('base.be')
        values = self.Tool._ai_values(Partner, {'name': 'X', 'country_id': 'Belgium', 'type': 'Invoice'})
        self.assertEqual(values['country_id'], country.id)
        self.assertEqual(values['type'], 'invoice')
        for bad in ({'nope': 1}, {'id': 3}, {'write_date': '2020-01-01'}, {'type': 'Moon'}, {}):
            with self.assertRaises(ValueError):
                self.Tool._ai_values(Partner, bad)

    def test_domain(self):
        Partner = self.env['res.partner']
        self.Tool._ai_domain(Partner, [{'field': 'country_id.name', 'operator': '=', 'value': 'Belgium'}])
        with self.assertRaises(ValueError):
            self.Tool._ai_domain(Partner, [{'field': 'name', 'operator': 'child_of', 'value': 1}])
        with self.assertRaises(ValueError):
            self.Tool._ai_domain(Partner, [{'field': 'nope', 'operator': '=', 'value': 1}])
        with self.assertRaises(ValueError):
            self.Tool._ai_domain(Partner, ['name'])

    def test_batch_limit(self):
        self.env['ir.config_parameter'].sudo().set_int('om_ai.tool_batch_limit', 2)
        self.assertEqual(self.Tool._ai_record_ids([1, '2', 1]), [1, 2])
        with self.assertRaises(ValueError):
            self.Tool._ai_record_ids([1, 2, 3])
        with self.assertRaises(ValueError):
            self.Tool._ai_record_ids([])

    def test_read_tools(self):
        result = self.run_tool('search_records', model='res.partner', limit=500,
                               filters=[{'field': 'id', 'operator': '=', 'value': self.partner.id}])
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['records'][0]['email'], 'tool@example.com')
        result = self.run_tool('read_record', model='res.partner', record_id=self.partner.id, fields=['email'])
        self.assertEqual(result, {'id': self.partner.id, 'display_name': 'AI Tool Partner',
                                  'email': 'tool@example.com'})
        result = self.run_tool('count_records', model='res.partner', group_by='type',
                               filters=[{'field': 'id', 'operator': '=', 'value': self.partner.id}])
        self.assertEqual(result['count'], 1)
        result = self.run_tool('read_record', model='res.partner', record_id=0)
        self.assertIn('error', result)

    def test_text_cut_unchanged(self):
        """Outside the MCP server, texts are cut at 500 characters, without a note."""
        self.partner.comment = '<p>%s</p>' % ('y' * 900)
        row = self.Tool._ai_format(self.partner, ['comment', 'email'])[0]
        self.assertEqual(len(row['comment']), 500)
        self.assertNotIn('truncated_fields', row)

    def test_change_tools_need_confirmation_and_roll_back(self):
        """Tools that change data are not read only; a failing call keeps nothing."""
        self.assertFalse(self.Tool._get_available(read_only=True).filtered(
            lambda tool: tool.code in ('create_records', 'update_records', 'delete_records')))
        result = self.run_tool('create_records', model='res.partner',
                               records=[{'name': 'Kept?'}, {'name': 'Bad', 'nope': 1}])
        self.assertIn('error', result)
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'Kept?')]))
        result = self.run_tool('update_records', model='res.partner', record_ids=[self.partner.id],
                               values={'phone': '123'})
        self.assertNotIn('error', result)
        self.assertEqual(self.partner.phone, '123')

    def test_groups_of_tools(self):
        tool = self.env.ref('om_ai.tool_find_models')
        tool.group_ids = self.env.ref('base.group_system')
        self.assertFalse(self.Tool._get_available(codes=['find_models']))
        tool.group_ids = False
        self.assertTrue(self.Tool._get_available(codes=['find_models']))

    # ------------------------------------------------------------------
    # Reads that meet records of other companies, paging, filters
    # ------------------------------------------------------------------
    def test_name_of_a_record_the_user_may_not_read(self):
        """A contact the user may read, whose company belongs to another company
        of the database: the read gives the name, as the web client does."""
        other = self.env['res.company'].create({'name': 'Tool Other Company'})
        hidden = self.env['res.partner'].create({'name': 'Hidden Corp', 'company_id': other.id, 'is_company': True})
        contact = self.env['res.partner'].create({'name': 'Visible Contact', 'parent_id': hidden.id,
                                                  'company_id': False})
        self.env.invalidate_all()
        result = self.run_tool('read_record', model='res.partner', record_id=contact.id, fields=['parent_id'])
        self.assertNotIn('error', result)
        self.assertEqual(result['parent_id'], 'Hidden Corp')
        self.env.invalidate_all()
        result = self.run_tool('search_records', model='res.partner', fields=['parent_id', 'email'],
                               filters=[{'field': 'id', 'operator': '=', 'value': contact.id}])
        self.assertEqual(result['records'][0]['parent_id'], 'Hidden Corp')

    def test_unreadable_field_left_out(self):
        """A field the user may not read is left out of the row, the others come."""
        original = OmAiTool._ai_format_value

        def format_value(tool, record, field):
            if field.name == 'email':
                raise AccessError(_('no'))
            return original(tool, record, field)

        with patch.object(OmAiTool, '_ai_format_value', format_value):
            result = self.run_tool('read_record', model='res.partner', record_id=self.partner.id,
                                   fields=['email', 'name'])
        self.assertNotIn('error', result)
        self.assertEqual(result['name'], 'AI Tool Partner')
        self.assertNotIn('email', result)
        self.assertEqual(result['skipped_fields'], ['email'])

    def test_paging(self):
        self.env['res.partner'].create([{'name': 'Paged Partner %02d' % index} for index in range(15)])
        filters = [{'field': 'name', 'operator': '=ilike', 'value': 'paged partner%'}]
        first = self.run_tool('search_records', model='res.partner', filters=filters, limit=10, order='name')
        self.assertEqual(first['total'], 15)
        self.assertEqual(first['next_offset'], 10)
        self.assertEqual(first['records'][0]['name'], 'Paged Partner 00')
        second = self.run_tool('search_records', model='res.partner', filters=filters, limit=10, order='name',
                               offset=first['next_offset'])
        self.assertEqual([row['name'] for row in second['records']],
                         ['Paged Partner %02d' % index for index in range(10, 15)])
        self.assertEqual(second['total'], 15)
        self.assertNotIn('next_offset', second)
        for offset in (-1, MAX_OFFSET + 1, True, 1.5):
            result = self.run_tool('search_records', model='res.partner', filters=filters, offset=offset)
            self.assertIn('error', result, offset)

    def test_alternatives_and_negations(self):
        Partner = self.env['res.partner']
        one, two, _three = Partner.create([{'name': 'Either One'}, {'name': 'Either Two'}, {'name': 'Either Three'}])
        result = self.run_tool('search_records', model='res.partner', filters=[{'any_of': [
            [{'field': 'name', 'operator': '=', 'value': 'Either One'}],
            [{'field': 'name', 'operator': '=', 'value': 'Either Two'}],
        ]}])
        self.assertEqual({row['id'] for row in result['records']}, {one.id, two.id})
        result = self.run_tool('count_records', model='res.partner', filters=[
            {'field': 'name', 'operator': '=ilike', 'value': 'either%'},
            {'not': [{'field': 'name', 'operator': '=', 'value': 'Either One'}]},
        ])
        self.assertEqual(result['count'], 2)
        # an unknown field inside a group is refused like any other
        result = self.run_tool('search_records', model='res.partner', filters=[{'any_of': [
            [{'field': 'nope', 'operator': '=', 'value': 1}]]}])
        self.assertIn('error', result)

    def test_filter_limits(self):
        Partner = self.env['res.partner']
        leaf = {'field': 'name', 'operator': '=', 'value': 'x'}
        nested = [leaf]
        for _depth in range(MAX_FILTER_DEPTH + 1):
            nested = [{'not': nested}]
        bad_filters = (
            nested,
            [leaf] * (MAX_FILTER_LEAVES + 1),
            [{'any_of': [[leaf]], 'not': [leaf]}],
            [{'any_of': []}],
            [{'not': []}],
            [{'field': 'country_id.name.x', 'operator': '=', 'value': 'x'}],
            [{'field': 'name.id', 'operator': '=', 'value': 'x'}],
        )
        for filters in bad_filters:
            with self.assertRaises(ValueError):
                self.Tool._ai_domain(Partner, filters)
        self.Tool._ai_domain(Partner, [leaf] * MAX_FILTER_LEAVES)

    def test_path_through_blocked_model(self):
        """A filter may not reach a model the tools may not read."""
        Partner = self.env['res.partner']

        def check_operation(tool, Model, operation):
            if Model._name == 'res.country':
                raise AccessError(_('no'))
            return True

        with patch.object(OmAiTool, '_ai_check_operation', check_operation):
            with self.assertRaises(AccessError):
                self.Tool._ai_domain(Partner, [{'field': 'country_id.code', 'operator': '=', 'value': 'BE'}])
            with self.assertRaises(AccessError):
                self.Tool._ai_domain(Partner, [{'field': 'country_id', 'operator': '=', 'value': 'Belgium'}])
            # an id does not read the other model
            self.Tool._ai_domain(Partner, [{'field': 'country_id', 'operator': '=', 'value': 1}])

    def test_ids_are_whole_numbers(self):
        for bad in (True, [False], [1.5], ['x']):
            with self.assertRaises(ValueError):
                self.Tool._ai_record_ids(bad)
        self.assertEqual(self.Tool._ai_record_ids([2.0, '3']), [2, 3])
        result = self.run_tool('read_record', model='res.partner', record_id=True)
        self.assertIn('error', result)
