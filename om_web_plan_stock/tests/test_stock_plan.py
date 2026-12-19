from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestStockPlan(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other_company = cls.env['res.company'].create({'name': 'Plan Other Company'})
        cls.env.user.company_ids |= cls.other_company
        cls.parent = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1).lot_stock_id
        cls.other_parent = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.other_company.id)], limit=1).lot_stock_id
        Plan = cls.env['om.web.plan']
        cls.plan = Plan.create({'name': 'Hall', 'res_model': 'stock.location', 'company_id': cls.company.id})
        cls.plan_2 = Plan.create({'name': 'Mezzanine', 'res_model': 'stock.location', 'company_id': cls.company.id})
        cls.other_plan = Plan.create(
            {'name': 'Other Hall', 'res_model': 'stock.location', 'company_id': cls.other_company.id})
        Location = cls.env['stock.location']
        cls.bin_1 = Location.create({'name': 'PLAN-1', 'location_id': cls.parent.id, 'plan_id': cls.plan.id,
                                     'plan_x': 10, 'plan_y': 10, 'plan_width': 5, 'plan_height': 5})
        cls.bin_2 = Location.create({'name': 'PLAN-2', 'location_id': cls.parent.id, 'plan_id': cls.plan_2.id,
                                     'plan_x': 20, 'plan_y': 20})
        cls.bin_3 = Location.create({'name': 'PLAN-3', 'location_id': cls.parent.id})
        cls.other_bin = Location.create(
            {'name': 'PLAN-OTHER', 'location_id': cls.other_parent.id, 'company_id': cls.other_company.id})

    def _create_view(self, arch):
        return self.env['ir.ui.view'].create({
            'name': 'test plan view',
            'model': 'stock.location',
            'type': 'plan',
            'arch': arch,
        })

    # -------------------------------------------------------------------------
    # Arch
    # -------------------------------------------------------------------------

    def test_valid_view(self):
        view = self._create_view("""
            <plan string="Bins" color="om_plan_fill,usage,warehouse_id" color_map="empty:muted,full:#DC2626"
                  label="name" default_width="5" default_height="7.5" default_shape="circle" edit="0">
                <field name="complete_name" string="Name"/>
                <field name="om_plan_products"/>
            </plan>""")
        self.assertEqual(view.type, 'plan')

    def test_wrong_attributes_rejected(self):
        with self.assertRaisesRegex(ValidationError, 'Invalid attributes'):
            self._create_view('<plan date_start="create_date"/>')
        with self.assertRaisesRegex(ValidationError, 'does not exist'):
            self._create_view('<plan color="no_such_field"/>')
        with self.assertRaisesRegex(ValidationError, 'selection, many2one or boolean'):
            self._create_view('<plan color="name"/>')
        with self.assertRaisesRegex(ValidationError, 'needs the attribute color'):
            self._create_view('<plan color_map="empty:muted"/>')
        with self.assertRaisesRegex(ValidationError, 'value:colour pairs'):
            self._create_view('<plan color="usage" color_map="internal:pink"/>')
        with self.assertRaisesRegex(ValidationError, 'label does not exist'):
            self._create_view('<plan label="no_such_field"/>')
        with self.assertRaisesRegex(ValidationError, 'percentage of the plan'):
            self._create_view('<plan default_width="150"/>')
        with self.assertRaisesRegex(ValidationError, 'percentage of the plan'):
            self._create_view('<plan default_height="0"/>')
        with self.assertRaisesRegex(ValidationError, 'default_shape'):
            self._create_view('<plan default_shape="triangle"/>')
        with self.assertRaisesRegex(ValidationError, 'must be 0 or 1'):
            self._create_view('<plan edit="yes"/>')
        with self.assertRaisesRegex(ValidationError, 'children can only be fields'):
            self._create_view('<plan><div/></plan>')
        with self.assertRaisesRegex(ValidationError, 'Invalid attributes'):
            self._create_view('<plan><field name="name" widget="x"/></plan>')

    # -------------------------------------------------------------------------
    # Positions
    # -------------------------------------------------------------------------

    def test_positions_stay_inside_the_plan(self):
        for values in (
            {'plan_x': -1},
            {'plan_y': 100.5},
            {'plan_width': 0},
            {'plan_height': 101},
            {'plan_x': 96, 'plan_width': 5},
            {'plan_y': 90, 'plan_height': 20},
        ):
            with self.subTest(values=values), self.assertRaisesRegex(ValidationError, 'must stay inside'):
                self.bin_1.write(values)
        # up to the edges is fine
        self.bin_1.write({'plan_x': 95, 'plan_y': 0, 'plan_width': 5, 'plan_height': 100})

    def test_plan_of_another_company_refused(self):
        with self.assertRaisesRegex(ValidationError, 'cannot be placed on'):
            self.other_bin.plan_id = self.plan

    def test_plan_model_kept_while_records_placed(self):
        with self.assertRaisesRegex(UserError, 'remove them from the plan'):
            self.plan.res_model = 'stock.warehouse'

    # -------------------------------------------------------------------------
    # Data of the view
    # -------------------------------------------------------------------------

    def _view_data(self, plan, domain=None, companies=None):
        Location = self.env['stock.location']
        if companies:
            Location = Location.with_context(allowed_company_ids=companies.ids)
        spec = {'name': {}, 'plan_x': {}}
        return Location.get_plan_view_data(domain or [('name', 'like', 'PLAN-')], plan.id, spec)

    def test_view_shows_records_of_its_plan_only(self):
        data = self._view_data(self.plan)
        self.assertEqual(data['plan']['id'], self.plan.id)
        self.assertEqual([r['id'] for r in data['records']], self.bin_1.ids)
        # the records of another plan are neither on this one nor waiting to be placed
        self.assertNotIn(self.bin_2.id, [r['id'] for r in data['unplaced']])
        self.assertIn(self.bin_3.id, [r['id'] for r in data['unplaced']])
        # a search dims records of the plan, it does not remove them
        data = self._view_data(self.plan, domain=[('name', '=', 'PLAN-3')])
        self.assertEqual([r['id'] for r in data['records']], self.bin_1.ids)
        self.assertEqual(data['matching_ids'], [])

    def test_view_shows_plans_and_records_of_the_company(self):
        data = self._view_data(self.plan, companies=self.company)
        plan_ids = [p['id'] for p in data['plans']]
        self.assertIn(self.plan.id, plan_ids)
        self.assertNotIn(self.other_plan.id, plan_ids)
        # records of another company cannot go on the plan
        self.assertNotIn(self.other_bin.id, [r['id'] for r in data['unplaced']])
        # a plan of another company is not opened, the first plan of the company is shown instead
        data = self._view_data(self.other_plan, companies=self.company)
        self.assertNotEqual(data['plan']['id'], self.other_plan.id)

    # -------------------------------------------------------------------------
    # Fill level
    # -------------------------------------------------------------------------

    def test_fill_level(self):
        product = self.env['product.product'].create({'name': 'Plan Product', 'is_storable': True})
        self.assertEqual(self.bin_1.om_plan_fill, 'empty')
        self.env['stock.quant']._update_available_quantity(product, self.bin_1, 4)
        self.bin_1.invalidate_recordset()
        self.assertEqual(self.bin_1.om_plan_fill, 'stock')
        self.assertEqual(self.bin_1.om_plan_quantity, 4)
        self.assertIn('Plan Product: 4', self.bin_1.om_plan_products)
        # the parent location counts what its bins hold
        self.assertGreaterEqual(self.parent.om_plan_quantity, 4)
        self.bin_1.om_plan_capacity = 4
        self.assertEqual(self.bin_1.om_plan_fill, 'full')
