# Products and variants show the same fields: a field hidden on one must not be readable on the other.
from lxml import etree

from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestProductFields(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'product.product' not in cls.env:
            cls.skipTest(cls, "Products are not installed.")
        cls.password = 'om-access-manager-product-pw'
        groups = 'base.group_user,product.group_product_manager'
        cls.user = new_test_user(cls.env, 'om_access_product_user', groups=groups, password=cls.password)
        cls.template = cls.env['product.template'].create({
            'name': 'Guarded', 'list_price': 77, 'default_code': 'REF-1', 'description_sale': 'Secret'})
        cls.variant = cls.template.product_variant_id
        cls.profile = cls.env['om.access.profile'].create({'name': 'Products', 'user_ids': [(6, 0, cls.user.ids)]})

    def setUp(self):
        super().setUp()
        self.authenticate(self.user.login, self.password)

    def _rules(self, *lines):
        self.profile.field_ids = [(5, 0, 0)] + [(0, 0, {
            'model_id': self.env['ir.model']._get_id(model),
            'field_id': self.env['ir.model.fields']._get(model, name).id, **values,
        }) for model, name, values in lines]

    def _call(self, record, method, *args):
        return self.make_jsonrpc_request(f'/web/dataset/call_kw/{record._name}/{method}', {
            'model': record._name, 'method': method, 'args': args, 'kwargs': {}})

    def _read(self, record, *names):
        row = self._call(record, 'read', record.ids, list(names))[0]
        return [row[name] for name in names]

    def test_hidden_on_the_product(self):
        self._rules(('product.template', 'description_sale', {'mode': 'hide'}),
                    ('product.template', 'list_price', {'mode': 'hide'}))
        self.assertEqual(self._read(self.template, 'description_sale', 'list_price'), [False, False])
        self.assertEqual(self._read(self.variant, 'description_sale', 'list_price', 'lst_price'), [False] * 3)
        with mute_logger('odoo.http'), self.assertRaises(JsonRpcException):
            self._call(self.variant, 'search_count', [('description_sale', '=', 'Secret')])

    def test_hidden_on_the_variant(self):
        self._rules(('product.product', 'lst_price', {'mode': 'hide'}))
        self.assertEqual(self._read(self.template, 'list_price'), [False])
        self.assertEqual(self._read(self.variant, 'list_price', 'lst_price'), [False] * 2)

    def test_hide_sale_prices(self):
        self.profile.hide_sale_prices = True
        self.assertEqual(self._read(self.variant, 'list_price', 'lst_price'), [False] * 2)
        if 'tax_string' in self.variant._fields:
            self.assertEqual(self._read(self.variant, 'tax_string'), [False])

    def test_read_only_and_condition(self):
        self._rules(('product.template', 'default_code', {'mode': 'readonly'}),
                    ('product.template', 'description_sale', {'mode': 'hide', 'condition': "list_price > 50"}))
        self._call(self.variant, 'write', self.variant.ids, {'default_code': 'NEW'})
        self.assertEqual(self.variant.default_code, 'REF-1')
        self.assertEqual(self._read(self.variant, 'description_sale'), [False])
        self.template.list_price = 10
        self.assertEqual(self._read(self.variant, 'description_sale'), ['Secret'])

    def test_own_rule_and_required(self):
        self._rules(('product.template', 'description_sale', {'mode': 'hide'}),
                    ('product.product', 'description_sale', {'mode': 'keep'}),
                    ('product.product', 'default_code', {'mode': 'required'}))
        self.assertEqual(self._read(self.template, 'description_sale'), [False])
        self.assertEqual(self._read(self.variant, 'description_sale'), ['Secret'])
        rules = self.env['om.access.profile'].with_user(self.user)._current_rules()
        self.assertEqual(rules.field_mode('product.product', 'default_code'), 'required')
        self.assertFalse(rules.field_mode('product.template', 'default_code'))

    def test_hidden_image_opens_the_form(self):
        self.template.image_1920 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
        urls = {record: f'/web/image/{record._name}/{record.id}/image_1920' for record in (self.template, self.variant)}
        images = {record: self.url_open(url).content for record, url in urls.items()}
        self._rules(('product.template', 'image_1920', {'mode': 'hide'}))
        for record, url in urls.items():
            for view_type in ('form', 'kanban', 'list'):
                views = self._call(record, 'get_views', [[False, view_type]])
                described = views['models'][record._name]['fields']
                arch = etree.fromstring(views['views'][view_type]['arch'])
                shown = {node.get('name') for node in arch.iter('field') if not any(
                    ancestor.tag == 'field' for ancestor in node.iterancestors())}
                self.assertFalse(shown - set(described), f"{record._name} {view_type}")
            row = self._call(record, 'web_read', record.ids, {'name': {}, 'image_1920': {}})[0]
            self.assertFalse(row['image_1920'])
            self.assertNotEqual(self.url_open(url).content, images[record])
