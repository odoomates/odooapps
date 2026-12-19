from odoo.fields import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestOmStockReservationWebsite(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Shop Company'})
        cls.env = cls.env(context={**cls.env.context, 'allowed_company_ids': cls.company.ids})
        Warehouse = cls.env['stock.warehouse']
        cls.warehouse = Warehouse.search([('company_id', '=', cls.company.id)], limit=1) or Warehouse.create(
            {'name': 'Main', 'code': 'MAIN', 'company_id': cls.company.id})
        cls.second = Warehouse.create({'name': 'Second', 'code': 'SEC', 'company_id': cls.company.id})
        cls.web_team, cls.wholesale = cls.env['crm.team'].create([{'name': 'Web'}, {'name': 'Wholesale'}])
        cls.website = cls.env['website'].create({
            'name': 'Shop', 'company_id': cls.company.id, 'salesteam_id': cls.web_team.id})
        cls.product = cls.env['product.product'].create({
            'name': 'Chair', 'is_storable': True, 'allow_out_of_stock_order': False})
        cls.stock(10, cls.warehouse)

    @classmethod
    def stock(cls, quantity, warehouse):
        cls.env['stock.quant']._update_available_quantity(cls.product, warehouse.lot_stock_id, quantity)

    def keep(self, quantity, warehouse=None, **values):
        return self.env['om.stock.reservation.keep'].create({
            'product_id': self.product.id, 'warehouse_id': (warehouse or self.warehouse).id,
            'quantity': quantity, **values})

    def offered(self, **kwargs):
        return self.website._get_product_available_qty(self.product.sudo(), **kwargs)

    def test_kept_for_another_team(self):
        self.assertEqual(self.offered(), 10)
        self.keep(4, team_ids=[Command.set(self.wholesale.ids)])
        self.assertEqual(self.offered(), 6)
        self.assertEqual(self.product.free_qty, 10, "only the shop hides it")
        self.website.om_reservation_hide_kept = False
        self.assertEqual(self.offered(), 10)

    def test_kept_for_the_shop(self):
        self.keep(4, team_ids=[Command.set((self.web_team | self.wholesale).ids)])
        self.assertEqual(self.offered(), 10)
        self.keep(3, picking_type_ids=[Command.set(self.warehouse.out_type_id.ids)])
        self.assertEqual(self.offered(), 10)
        # in two steps the first one reserves: what is kept for the delivery is out of reach
        self.warehouse.delivery_steps = 'pick_ship'
        self.assertEqual(self.offered(), 7)

    def test_website_without_team(self):
        self.website.salesteam_id = False
        self.keep(4, team_ids=[Command.set(self.wholesale.ids)])
        self.assertEqual(self.offered(), 6)

    def test_kept_for_nobody_counts_once(self):
        self.keep(2)
        self.keep(4, team_ids=[Command.set(self.wholesale.ids)])
        self.assertEqual(self.offered(), 4)

    def test_more_kept_than_in_stock(self):
        self.keep(50, team_ids=[Command.set(self.wholesale.ids)])
        self.assertEqual(self.offered(), 0)

    def test_warehouses(self):
        # nothing in the second warehouse: what is kept there takes nothing off the first
        self.keep(5, self.second, team_ids=[Command.set(self.wholesale.ids)])
        self.assertEqual(self.offered(), 10)
        self.stock(3, self.second)
        self.assertEqual(self.offered(), 10)
        self.assertEqual(self.offered(warehouse_id=self.second.id), 0)
        self.website.warehouse_id = self.warehouse
        self.assertEqual(self.offered(), 10)

    def test_the_order_can_reserve_what_is_offered(self):
        self.keep(4, team_ids=[Command.set(self.wholesale.ids)])
        orders = self.env['sale.order'].create([{
            'partner_id': self.env['res.partner'].create({'name': 'Visitor'}).id, 'team_id': team.id,
            'company_id': self.company.id, 'warehouse_id': self.warehouse.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 10})],
        } for team in (self.web_team, self.wholesale)])
        offered = self.offered()
        orders[0].action_confirm()
        self.assertEqual(sum(orders[0].picking_ids.move_ids.mapped('quantity')), offered)
        self.assertEqual(self.offered(), 0)
        orders[1].action_confirm()
        self.assertEqual(sum(orders[1].picking_ids.move_ids.mapped('quantity')), 4)

    def test_cart_is_limited(self):
        self.keep(4, team_ids=[Command.set(self.wholesale.ids)])
        cart = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Visitor'}).id, 'website_id': self.website.id,
            'company_id': self.company.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 2})]})
        self.assertEqual(cart._get_free_qty(self.product), 6)
        self.assertEqual(self.product._get_max_quantity(self.website, cart), 4)
