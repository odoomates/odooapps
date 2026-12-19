from lxml import etree

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestWebCompare(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partners = cls.env['res.partner'].create([
            {'name': f'Compare {index}', 'partner_latitude': latitude, 'partner_longitude': longitude}
            for index, (latitude, longitude) in enumerate([(10, 5), (30, 5), (30, 5), (20, 5), (5, 5), (1, 5), (2, 5)])
        ])

    def _view(self, arch):
        return self.env['ir.ui.view'].create({
            'name': 'test compare view',
            'model': 'res.partner',
            'type': 'compare',
            'arch': arch,
        })

    def test_arch_validation(self):
        self._view('<compare max="4" highlight="1"><field name="email"/><group string="Place">'
                   '<field name="partner_latitude" best="max"/></group>'
                   '<matrix field="child_ids" row="function" value="email"/></compare>')
        wrong_archs = [
            ('<compare><field name="email" best="min"/></compare>', 'needs a number, amount or date'),
            ('<compare><field name="partner_latitude" best="lowest"/></compare>', 'must be min or max'),
            ('<compare max="20"><field name="email"/></compare>', 'from 2 to 10'),
            ('<compare highlight="yes"><field name="email"/></compare>', 'highlight must be 0 or 1'),
            ('<compare colour="1"><field name="email"/></compare>', 'Invalid attributes'),
            ('<compare><separator/></compare>', 'children can only be'),
            ('<compare><group><group><field name="email"/></group></group></compare>', 'children can only be'),
            ('<compare><matrix field="parent_id" row="name" value="email"/></compare>', 'one2many or many2many'),
            ('<compare><matrix field="child_ids" row="no_field" value="email"/></compare>', 'does not exist'),
            ('<compare><matrix field="child_ids" row="name" value="email" best="min"/></compare>', 'numeric'),
            ('<compare><matrix field="child_ids" row="name" value="partner_latitude" currency="email"/></compare>',
             'currency field'),
            ('<compare image="email"><field name="email"/></compare>', 'image field'),
        ]
        for arch, message in wrong_archs:
            with self.subTest(arch=arch), self.assertRaisesRegex(ValidationError, message):
                self._view(arch)

    def test_record_limit(self):
        Partner = self.env['res.partner']
        with self.assertRaisesRegex(UserError, 'at most 6'):
            Partner.action_om_compare(self.partners.ids)
        with self.assertRaisesRegex(UserError, 'at least two'):
            Partner.action_om_compare(self.partners[:1].ids)
        action = Partner.action_om_compare(self.partners[:6].ids)
        self.assertEqual(action['context']['om_compare_ids'], self.partners[:6].ids)
        view = self._view('<compare max="2"><field name="email"/></compare>')
        with self.assertRaisesRegex(UserError, 'at most 2'):
            Partner.get_compare_data(self.partners[:3].ids, view.id)
        data = Partner.get_compare_data(self.partners[:2].ids, view.id)
        self.assertEqual([record['id'] for record in data['records']], self.partners[:2].ids)

    def test_access(self):
        other_company = self.env['res.company'].create({'name': 'Other Compare Company'})
        hidden = self.env['res.partner'].create({'name': 'Hidden', 'company_id': other_company.id})
        user = new_test_user(self.env, login='compare_user', groups='base.group_user')
        self.assertNotIn(other_company, user.company_ids)
        Partner = self.env['res.partner'].with_user(user)
        ids = [self.partners[0].id, hidden.id]
        with self.assertRaises(AccessError):
            Partner.action_om_compare(ids)
        with self.assertRaises(AccessError):
            Partner.get_compare_data(ids)
        self.assertEqual(len(Partner.get_compare_data(self.partners[:2].ids)['records']), 2)

    def test_best_values(self):
        view = self._view('<compare><field name="partner_latitude" best="max"/>'
                          '<field name="partner_longitude" best="min"/><field name="email"/></compare>')
        partners = self.partners
        data = self.env['res.partner'].get_compare_data(partners[:4].ids, view.id)
        # both records with the highest value are best, nothing is best when all values are equal
        self.assertEqual(data['best'], {
            'partner_latitude': partners[1:3].ids,
            'partner_longitude': [],
        })
        data = self.env['res.partner'].get_compare_data(partners[3:6].ids, view.id)
        self.assertEqual(data['best']['partner_latitude'], partners[3].ids)

    def test_default_view(self):
        arch = etree.fromstring(self.env['res.partner'].get_view(view_type='compare')['arch'])
        names = arch.xpath('//field/@name')
        self.assertIn('email', names)
        self.assertNotIn('message_ids', names)
        self.assertNotIn('name', names)
