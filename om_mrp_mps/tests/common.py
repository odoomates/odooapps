from datetime import datetime, time, timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user


class MpsCommon(TransactionCase):
    """ A company of its own, so that nothing else is in its plan. Days are counted from today. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Plan Company'})
        cls.company.partner_id.tz = 'UTC'
        cls.company.om_mps_period_count = 20
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context={**cls.env.context, 'allowed_company_ids': cls.company.ids})
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)])
        cls.manager = new_test_user(
            cls.env, 'mps_manager', 'mrp.group_mrp_manager', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.worker = new_test_user(
            cls.env, 'mps_worker', 'mrp.group_mrp_user', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.today = datetime.now().date()
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.vendors = cls.env.ref('stock.stock_location_suppliers')
        cls.customers = cls.env.ref('stock.stock_location_customers')
        cls.stock = cls.warehouse.lot_stock_id

    @classmethod
    def receipt_route(cls, delay):
        """ Goods that simply arrive from outside, with or without the purchase app """
        return cls.env['stock.route'].create({
            'name': f'Receive in {delay} days', 'company_id': cls.company.id, 'product_selectable': True,
            'rule_ids': [Command.create({
                'name': 'Receive', 'action': 'pull', 'procure_method': 'make_to_stock', 'delay': delay,
                'location_src_id': cls.vendors.id, 'location_dest_id': cls.stock.id,
                'picking_type_id': cls.warehouse.in_type_id.id, 'company_id': cls.company.id,
            })],
        })

    @classmethod
    def make_product(cls, name, delay=None, stock=0, **values):
        product = cls.env['product.product'].create({'name': name, 'is_storable': True, **values})
        if delay is not None:
            product.route_ids = cls.receipt_route(delay)
        if stock:
            cls.env['stock.quant']._update_available_quantity(product, cls.stock, stock)
        return product

    @classmethod
    def make_bom(cls, product, components, **values):
        return cls.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id,
            'uom_id': product.uom_id.id,
            'company_id': cls.company.id,
            'bom_line_ids': [Command.create({
                'product_id': component.id, 'product_qty': quantity, 'uom_id': component.uom_id.id,
            }) for component, quantity in components],
            **values,
        })

    @classmethod
    def date(cls, day):
        return cls.today + timedelta(days=day)

    @classmethod
    def noon(cls, day):
        return datetime.combine(cls.date(day), time(12))

    @classmethod
    def plan_products(cls, *products, warehouse=None, **values):
        return cls.env['om.mps.item'].create([
            {'product_id': product.id, 'warehouse_id': (warehouse or cls.warehouse).id, **values}
            for product in products])

    @classmethod
    def make_move(cls, product, quantity, day, source=None, destination=None, done=False):
        source = source or cls.stock
        destination = destination or cls.customers
        move = cls.env['stock.move'].create({
            'product_id': product.id, 'product_uom_qty': quantity, 'uom_id': product.uom_id.id,
            'location_id': source.id, 'location_dest_id': destination.id, 'date': cls.noon(day),
            'company_id': cls.company.id,
        })
        move._action_confirm()
        if done:
            move.quantity = quantity
            move.picked = True
            move._action_done()
            move.date = cls.noon(day)
        return move

    def make_order(self, product, quantity, day, confirm=True):
        order = self.env['mrp.production'].create({
            'product_id': product.id, 'product_qty': quantity, 'uom_id': product.uom_id.id,
            'date_start': self.noon(day), 'company_id': self.company.id})
        if confirm:
            order.action_confirm()
        return order

    def compute(self, period='day', count=20):
        return self.env['om.mps.engine']._compute_plan(self.company, period, count)

    def node(self, product, warehouse=None, **options):
        return self.compute(**options).nodes[product.id, (warehouse or self.warehouse).id]

    def suggestions(self, product, warehouse=None, **options):
        """ ``[(day needed, day of arrival, quantity)]`` """
        return [
            (order['needed'], order['arrival'], order['quantity'])
            for order in self.node(product, warehouse, **options).orders if not order['with_parent']]

    def lines(self, *products, period='day', user=None, warehouse=None):
        """ The lines of the plan as the screen sends them. """
        warehouse = warehouse or self.warehouse
        data = self.env['om.mps.plan'].with_user(user or self.manager).get_plan(warehouse.id, period)
        ids = [product.id for product in products]
        return [
            {
                'product_id': row['product_id'], 'key': data['periods'][order['bucket']]['key'],
                'quantity': order['quantity'],
            } for row in data['rows'] for order in row['orders']
            if order['can_order'] and (not ids or row['product_id'] in ids)]

    def order(self, *products, period='day', user=None, warehouse=None):
        warehouse = warehouse or self.warehouse
        return self.env['om.mps.plan'].with_user(user or self.manager).create_orders(
            warehouse.id, self.lines(*products, period=period, user=user, warehouse=warehouse), period)

    def today_key(self, day=0):
        return fields.Date.to_string(self.date(day))
