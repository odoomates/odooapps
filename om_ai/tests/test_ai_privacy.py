from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command, Domain
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_ai.models.om_ai_privacy_rule import MASK


@tagged('post_install', '-at_install')
class TestAiPrivacy(TransactionCase):
    """What the privacy rules keep away from the tools, on every path."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login='ai_privacy_user', groups='base.group_user,base.group_partner_manager,'
                                                                          'om_ai.group_ai_user')
        cls.Tool = cls.env['om.ai.tool'].with_user(cls.user)
        cls.parent = cls.env['res.partner'].create({
            'name': 'Privacy Parent', 'city': 'Gent', 'phone': '+32470112233', 'comment': 'secret note'})
        cls.child = cls.env['res.partner'].create({
            'name': 'Privacy Child', 'parent_id': cls.parent.id, 'city': 'Bruges', 'type': 'other'})

    def rule(self, model='res.partner', hidden=(), masked=(), **values):
        def fields_of(names):
            return [Command.set([self.env['ir.model.fields']._get(model, name).id for name in names])]
        if hidden or masked or values.get('record_domain'):
            values['protection'] = 'parts'
        return self.env['om.ai.privacy.rule'].create({
            'model_id': self.env['ir.model']._get_id(model), 'hidden_field_ids': fields_of(hidden),
            'masked_field_ids': fields_of(masked), **values})

    def run_tool(self, code, **arguments):
        tool = self.Tool._get_available(codes=[code])
        self.assertTrue(tool, code)
        return tool._execute(arguments)

    def search(self, *filters, fields=('name',), **options):
        return self.run_tool('search_records', model='res.partner', fields=list(fields),
                             filters=[dict(zip(('field', 'operator', 'value'), item, strict=True)) for item in filters],
                             **options)

    def test_no_rule_no_change(self):
        self.assertFalse(self.Tool._ai_protects_fields())
        self.assertIsNone(self.Tool._ai_scope(self.env['res.partner']))
        self.assertEqual(self.search(('id', '=', self.child.id), fields=['city'])['records'][0]['city'], 'Bruges')

    def test_hidden_field(self):
        self.rule(hidden=['city'])
        listed = self.run_tool('model_fields', model='res.partner')['fields']
        self.assertNotIn('city', [entry['name'] for entry in listed])
        record = self.run_tool('read_record', model='res.partner', record_id=self.child.id)
        self.assertNotIn('city', str(record))
        self.assertNotIn('Bruges', str(record), 'copies such as the address are hidden with it')
        for path in ('city', 'parent_id.city'):
            self.assertIn('error', self.search((path, '=', 'Gent')))
        self.assertNotIn('city', self.Tool._ai_query_fields_info(self.Tool.env['res.partner']), 'no sorting on it')
        self.assertIn('error', self.run_tool('aggregate_records', model='res.partner', group_by=['city']))
        Partner = self.Tool.env['res.partner']
        for values in ({'city': 'Ypres'}, {'child_ids': [{'name': 'New', 'city': 'Ypres'}]}):
            with self.assertRaises(ValueError):
                self.Tool._ai_values(Partner, values)

    def test_masked_field(self):
        self.rule(masked=['phone'])
        row = self.search(('id', '=', self.parent.id), fields=['phone'])['records'][0]
        self.assertEqual(row['phone'], MASK + '2233')
        self.assertIn('error', self.search(('phone', 'ilike', '+3247')))

    def test_whole_model(self):
        self.rule()
        for code, arguments in (
                ('search_records', {}), ('model_fields', {}), ('count_records', {}),
                ('read_record', {'record_id': self.parent.id})):
            self.assertIn('error', self.run_tool(code, model='res.partner', **arguments), code)
        listed = self.run_tool('find_models', query='contact')
        self.assertNotIn("'res.partner'", str(listed))
        # a link to the model shows no name
        shown = self.run_tool('search_records', model='res.users', fields=['login', 'partner_id'], filters=[
            {'field': 'id', 'operator': '=', 'value': self.user.id}])
        self.assertNotIn(self.user.partner_id.name, str(shown.get('records')))
        # what is written on its records stays away too
        self.parent.message_post(body='About the parent')
        Message = self.Tool.env['mail.message']
        scope = self.Tool._ai_scope(Message)
        self.assertFalse(Message.sudo().search_count(scope & self._message_domain(self.parent)))
        attachment = self.env['ir.attachment'].create({
            'name': 'a.txt', 'raw': b'text', 'res_model': 'res.partner', 'res_id': self.parent.id})
        self.assertIn('error', self.run_tool('read_attachment', attachment_id=attachment.id))

    @staticmethod
    def _message_domain(record):
        return Domain('model', '=', record._name) & Domain('res_id', '=', record.id)

    def test_record_filter(self):
        self.rule(record_domain="[('city', '!=', 'Gent')]")
        found = self.search(('id', 'in', (self.parent | self.child).ids), fields=['name', 'parent_id'])['records']
        self.assertEqual([row['id'] for row in found], self.child.ids)
        self.assertEqual(found[0]['parent_id'], '#%s' % self.parent.id)
        self.assertEqual(found[0]['display_name'], '#%s, Privacy Child' % self.parent.id)
        self.assertIn('error', self.run_tool('read_record', model='res.partner', record_id=self.parent.id))
        self.assertFalse(self.search(('parent_id.name', '=', 'Privacy Parent'))['records'])
        self.parent.message_post(body='About the parent')
        self.child.message_post(body='About the child')
        Message = self.env['mail.message']
        scope = self.Tool._ai_scope(self.Tool.env['mail.message'])
        self.assertFalse(Message.search_count(scope & self._message_domain(self.parent)))
        self.assertTrue(Message.search_count(scope & self._message_domain(self.child)))

    def test_rule_checks(self):
        with self.assertRaises(ValidationError):
            self.rule(record_domain="[('no_field', '=', 1)]")
        rule = self.rule(hidden=['city'])
        rule.active = False
        self.assertFalse(self.Tool._ai_protects_fields())
        with self.assertRaises(AccessError):
            self.env['om.ai.privacy.rule'].with_user(self.user).search([])
