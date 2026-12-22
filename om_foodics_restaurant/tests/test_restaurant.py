import copy

from odoo.tests import tagged

from odoo.addons.om_foodics.tests.common import BRANCHES, FoodicsCommon

SECTIONS = [
    {'id': 'sec-1', 'name': 'Indoor', 'deleted_at': None, 'tables': [
        {'id': 'tb-1', 'name': 'T1', 'seats': 4, 'deleted_at': None},
        {'id': 'tb-2', 'name': 'T2', 'seats': 2, 'deleted_at': None}]},
    {'id': 'sec-2', 'name': 'Terrace', 'deleted_at': None, 'tables': [
        {'id': 'tb-3', 'name': 'Garden', 'seats': 6, 'deleted_at': None}]},
]


@tagged('post_install', '-at_install')
class TestFoodicsRestaurant(FoodicsCommon):

    @classmethod
    def restaurant_routes(cls, **kwargs):
        routes = cls.routes(**kwargs)
        branches = copy.deepcopy(BRANCHES)
        branches[0]['sections'] = SECTIONS
        routes['GET branches'] = {'data': branches, 'links': {'next': None}, 'meta': {'last_page': 1}}
        return routes

    def test_floors_tables_orders(self):
        fake = self.connect(self.restaurant_routes())
        params = next(c[2] for c in fake.calls if c[1] == 'branches')
        self.assertIn('sections.tables', params['include'])
        config = self.branch().record_id
        self.assertTrue(config.module_pos_restaurant)
        self.assertEqual(sorted(config.floor_ids.mapped('name')), ['Indoor', 'Terrace'])
        tables = config.floor_ids.table_ids
        self.assertEqual(sorted(tables.mapped('display_name')), ['Indoor, 1', 'Indoor, 2', 'Terrace, 1'])
        self.assertEqual(tables.filtered(lambda t: t.display_name == 'Indoor, 1').seats, 4)
        # a branch without sections keeps the default floor of Odoo
        self.assertTrue(self.branch('br-2').record_id.floor_ids)
        # connecting again makes nothing twice
        self.connect(self.restaurant_routes())
        self.assertEqual(len(self.env['om.foodics.table'].search([('backend_id', '=', self.backend.id)])), 3)
        self.assertEqual(len(config.floor_ids), 2)

        self.import_menu()
        orders = self.sample()
        orders[0].update(type=1, guests=3, table={'id': 'tb-2', 'name': 'T2'})
        self.import_day(orders=orders)
        dine_in = self.foodics_order('o-1')
        self.assertEqual(dine_in.table_id.display_name, 'Indoor, 2')
        self.assertEqual(dine_in.customer_count, 3)
        self.assertEqual(dine_in.preset_id, self.env.ref('pos_restaurant.pos_takein_preset'))
        self.assertEqual(self.foodics_order('o-2').preset_id, self.env.ref('pos_restaurant.pos_delivery_preset'))
        self.assertEqual(dine_in.session_id.state, 'closed')
