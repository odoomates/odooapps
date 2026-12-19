from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMapView(TransactionCase):

    def _create_view(self, model, arch):
        return self.env['ir.ui.view'].create({
            'name': 'test map view',
            'model': model,
            'type': 'map',
            'arch': arch,
        })

    def test_valid_views(self):
        view = self._create_view('res.users', """
            <map res_partner="partner_id" routing="1" hide_name="0" default_order="login desc"
                 panel_title="Users" limit="40">
                <field name="login" string="Login"/>
                <field name="company_id"/>
            </map>""")
        self.assertEqual(view.type, 'map')
        self._create_view('res.partner', '<map res_partner="id"><field name="email"/></map>')

    def test_wrong_attribute_rejected(self):
        with self.assertRaisesRegex(ValidationError, 'Invalid attributes'):
            self._create_view('res.users', '<map res_partner="partner_id" date_start="create_date"/>')

    def test_res_partner_required_and_checked(self):
        with self.assertRaisesRegex(ValidationError, 'res_partner'):
            self._create_view('res.users', '<map routing="1"/>')
        with self.assertRaisesRegex(ValidationError, 'does not exist'):
            self._create_view('res.users', '<map res_partner="no_such_field"/>')
        # a many2one, but not to contacts
        with self.assertRaisesRegex(ValidationError, 'many2one field to contacts'):
            self._create_view('res.users', '<map res_partner="company_id"/>')
        # the records are not contacts
        with self.assertRaisesRegex(ValidationError, 'only be used on contacts'):
            self._create_view('res.users', '<map res_partner="id"/>')

    def test_wrong_values_rejected(self):
        with self.assertRaisesRegex(ValidationError, 'must be 0 or 1'):
            self._create_view('res.users', '<map res_partner="partner_id" routing="yes"/>')
        with self.assertRaisesRegex(ValidationError, 'positive number'):
            self._create_view('res.users', '<map res_partner="partner_id" limit="-5"/>')
        with self.assertRaisesRegex(ValidationError, 'default_order'):
            self._create_view('res.users', '<map res_partner="partner_id" default_order="no_such_field"/>')
        with self.assertRaisesRegex(ValidationError, 'children can only be fields'):
            self._create_view('res.users', '<map res_partner="partner_id"><div/></map>')
        with self.assertRaisesRegex(ValidationError, 'Invalid attributes'):
            self._create_view('res.users', '<map res_partner="partner_id"><field name="login" widget="x"/></map>')
