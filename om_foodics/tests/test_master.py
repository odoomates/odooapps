from odoo.tests import tagged

from .common import FoodicsCommon, mock_foodics


@tagged('post_install', '-at_install')
class TestFoodicsMaster(FoodicsCommon):

    def test_connect_branches_payment_methods(self):
        self.connect()
        backend = self.backend
        self.assertEqual(backend.state, 'connected')
        self.assertEqual(backend.business_name, 'Shawarma House')
        self.assertEqual(backend.business_timezone, '+03:00')
        self.assertTrue(backend.tax_included)
        self.assertEqual(backend.branch_ids.mapped('external_id'), ['br-1', 'br-2'])
        configs = backend.branch_ids.record_id
        self.assertEqual(len(configs), 2)
        self.assertEqual(set(configs.company_id.ids), {self.company.id})
        methods = {b.external_id: b.record_id for b in backend.payment_method_ids}
        self.assertFalse(methods['pm-cash'], "cash: one method per branch")
        self.assertEqual(methods['pm-card'].journal_id.type, 'bank')
        self.assertFalse(methods['pm-house'].journal_id, "house account: paid later on the customer account")
        cash = backend.branch_ids.cash_method_id
        self.assertEqual(len(cash), 2)
        self.assertEqual(len(cash.journal_id), 2, "a cash journal per point of sale")
        self.assertEqual(set(cash.journal_id.mapped('type')), {'cash'})
        branch = self.branch()
        self.assertEqual(set(branch.record_id.payment_method_ids.ids),
                         {methods['pm-card'].id, methods['pm-house'].id, branch.cash_method_id.id})

    def test_wrong_token(self):
        routes = self.routes()
        routes['GET whoami'] = (401, {'message': 'Unauthenticated.'})
        with mock_foodics(routes):
            self.backend.action_connect()
        self.assertEqual(self.backend.state, 'error')
        self.assertIn('401', self.backend.last_error)

    def test_menu_mapping(self):
        self.connect()
        self.import_menu()
        Binding = self.env['om.foodics.product']
        shawarma = Binding._fdk_record(self.backend, 'p-shaw')
        self.assertEqual(shawarma.default_code, 'SHW-01')
        self.assertEqual(shawarma.barcode, '6281000000011')
        self.assertEqual(shawarma.list_price, 23)
        self.assertTrue(shawarma.available_in_pos)
        self.assertEqual(shawarma.pos_categ_ids.name, 'Sandwiches')
        self.assertEqual(shawarma.taxes_id.amount, 15)
        self.assertTrue(shawarma.taxes_id.price_include)
        cheese = Binding._fdk_record(self.backend, 'mo-cheese')
        self.assertEqual(cheese.list_price, 3.45)
        delivery = Binding._fdk_record(self.backend, 'ch-del')
        self.assertEqual(delivery.type, 'service')
        meal = Binding._fdk_record(self.backend, 'cb-meal:sz-1')
        self.assertEqual(meal.type, 'combo')
        self.assertEqual(meal.list_price, 25, "the cheapest choice of each item")
        drinks = meal.combo_ids.filtered(lambda c: 'Drink' in c.name)
        self.assertEqual(sorted(drinks.combo_item_ids.mapped('extra_price')), [0, 1])
        # branch prices: a pricelist for Malqa on its point of sale
        malqa = self.branch('br-2')
        self.assertTrue(malqa.pricelist_id)
        self.assertEqual(malqa.pricelist_id.item_ids.fixed_price, 25)
        self.assertEqual(malqa.record_id.pricelist_id, malqa.pricelist_id)
        self.assertFalse(self.branch('br-1').pricelist_id)

    def test_menu_import_idempotent_and_links_existing(self):
        existing = self.env['product.product'].create({'name': 'Our Cola', 'default_code': 'COLA',
                                                       'list_price': 4.0})
        self.connect()
        self.import_menu()
        Binding = self.env['om.foodics.product']
        self.assertEqual(Binding._fdk_record(self.backend, 'p-cola'), existing)
        self.assertEqual(existing.name, 'Our Cola', "a product of the user is linked, not changed")
        self.assertEqual(existing.list_price, 4.0)
        counts = (self.env['product.product'].search_count([]), Binding.search_count([]),
                  self.env['product.combo'].search_count([]), self.env['pos.category'].search_count([]))
        self.import_menu()
        self.assertEqual(counts, (self.env['product.product'].search_count([]), Binding.search_count([]),
                                  self.env['product.combo'].search_count([]),
                                  self.env['pos.category'].search_count([])))

    def test_customers(self):
        self.connect()
        with mock_foodics(self.routes()):
            self.backend._fdk_import_customers()
            self.backend._fdk_import_customers()
        sara = self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-1')
        self.assertEqual(sara.email, 'sara@example.com')
        self.assertEqual(sara.phone, '+966 501234567')
        self.assertEqual(sara.child_ids.street, 'King Fahd Rd 12')
        self.assertEqual(self.env['res.partner'].search_count([('email', '=', 'sara@example.com')]), 1)
        self.assertEqual(self.backend.balance_total, 120.5)
