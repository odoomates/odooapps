from odoo.tests import tagged

from odoo.addons.om_foodics.tests.common import OPTIONS, PRODUCTS, page
from odoo.addons.om_foodics_stock.tests.common import ITEMS, FoodicsStockCommon


def _ingredient(item_id, quantity, inactive=()):
    item = next(i for i in ITEMS if i['id'] == item_id)
    return {**item, 'pivot': {'quantity': quantity, 'inactive_in_order_types': list(inactive)}}


RECIPES = {
    # a shawarma: 150 g of chicken and a bread; its packaging only for the deliveries
    'p-shaw': [_ingredient('ii-chicken', 150), _ingredient('ii-bread', 1),
               _ingredient('ii-oil', 5, inactive=(1, 2, 3, 4))],
    # the cola is its own inventory item: no kit
    'p-cola': [_ingredient('ii-cola', 1)],
    'mo-cheese': [_ingredient('ii-chicken', 30)],
}


def with_recipes(objects, recipes):
    def answer(params, _json):
        if 'ingredients' not in (params.get('include') or ''):
            return page(objects)
        return page([{**o, 'ingredients': recipes.get(o['id'], [])} for o in objects])
    return answer


@tagged('post_install', '-at_install')
class TestFoodicsRecipes(FoodicsStockCommon):

    @classmethod
    def routes(cls, recipes=None, **kwargs):
        routes = super().routes(**kwargs)
        recipes = RECIPES if recipes is None else recipes
        routes['GET products'] = with_recipes(PRODUCTS, recipes)
        routes['GET modifier_options'] = with_recipes(OPTIONS, recipes)
        return routes

    def menu_product(self, external_id):
        return self.env['om.foodics.product']._fdk_record(self.backend, external_id)

    def kit(self, product):
        return self.env['mrp.bom'].search([('product_id', '=', product.id)])

    def test_kits(self):
        self.import_inventory()
        shawarma = self.menu_product('p-shaw')
        kit = self.kit(shawarma)
        self.assertEqual(kit.type, 'phantom')
        chicken, bread = self.item('ii-chicken'), self.item('ii-bread')
        lines = {(line.product_id, line.product_uom_id): line.product_qty for line in kit.bom_line_ids}
        self.assertEqual(lines, {(chicken, self.env.ref('uom.product_uom_gram')): 150,
                                 (bread, self.env.ref('uom.product_uom_unit')): 1},
                         "the oil is inactive in every order type")
        self.assertFalse(self.kit(self.menu_product('p-cola')), "an item sold as it is: no kit")
        cheese = self.kit(self.menu_product('mo-cheese'))
        self.assertEqual(cheese.bom_line_ids.product_qty, 30)
        # again: the same kits
        boms = self.env['mrp.bom'].search_count([])
        self.import_inventory()
        self.assertEqual(self.env['mrp.bom'].search_count([]), boms)
        self.assertEqual(self.kit(shawarma), kit)
        # the recipe changes: the kit is changed (never used yet)
        recipes = {**RECIPES, 'p-shaw': [_ingredient('ii-chicken', 180), _ingredient('ii-bread', 1)]}
        self.import_inventory(recipes=recipes)
        self.assertEqual(self.kit(shawarma), kit)
        self.assertEqual(kit.bom_line_ids.filtered(lambda line: line.product_id == chicken).product_qty, 180)
        # no ingredient anymore: archived
        self.import_inventory(recipes={})
        self.assertFalse(kit.active)

    def test_user_bom_kept(self):
        shawarma = self.menu_product('p-shaw')
        own = self.env['mrp.bom'].create({'product_tmpl_id': shawarma.product_tmpl_id.id, 'type': 'phantom',
                                          'bom_line_ids': [(0, 0, {'product_id': self.oil.id, 'product_qty': 1})]})
        self.import_inventory()
        self.assertEqual(self.env['mrp.bom'].search([('product_tmpl_id', '=', shawarma.product_tmpl_id.id)]), own)
        self.assertEqual(own.bom_line_ids.product_id, self.oil)

    def test_sales_consume_the_recipes(self):
        """ The imported sales consume the ingredients through the kits; the Foodics consumption of the
        orders is then not imported (it would count twice). """
        self.import_inventory()
        chicken, bread, cola = self.item('ii-chicken'), self.item('ii-bread'), self.item('ii-cola')
        branch = self.location('br-1')
        self.import_day()
        # o-1: 2 shawarmas + 1 cheese, o-3: a combo (shawarma + cola), o-4: one shawarma returned
        self.assertAlmostEqual(self.qty(chicken, branch), -(2 * 0.15 + 0.03 + 0.15 - 0.15))
        self.assertEqual(self.qty(bread, branch), -2)
        self.assertEqual(self.qty(cola, branch), -3, "o-2, o-3 and o-6")
        self.import_stock(counts=[])
        self.assertEqual(self.qty(bread, branch), -2, "the consumption of the orders in Foodics is not imported")
        transactions = self.env['om.foodics.stock.transaction'].search([('backend_id', '=', self.backend.id)])
        self.assertNotIn('t-sales', transactions.mapped('external_id'))

    def test_used_kit_replaced(self):
        self.import_inventory()
        shawarma = self.menu_product('p-shaw')
        kit = self.kit(shawarma)
        self.import_day()
        recipes = {**RECIPES, 'p-shaw': [_ingredient('ii-chicken', 180), _ingredient('ii-bread', 1)]}
        self.import_inventory(recipes=recipes)
        self.assertFalse(kit.active, "used by the sales: kept for their returns")
        new = self.kit(shawarma)
        self.assertNotEqual(new, kit)
        self.assertEqual(new.bom_line_ids.filtered(lambda line: line.product_id == self.item('ii-chicken')).product_qty,
                         180)
        self.assertEqual(self.env['om.foodics.recipe']._fdk_record(self.backend, 'product:p-shaw'), new)

    def test_recipes_off(self):
        self.backend.import_recipes = False
        self.import_inventory()
        self.assertFalse(self.env['om.foodics.recipe'].search([('backend_id', '=', self.backend.id)]))
        self.import_stock(counts=[])
        self.assertEqual(self.qty(self.item('ii-bread'), self.location('br-1')), -3,
                         "without kits the Foodics consumption is imported")

