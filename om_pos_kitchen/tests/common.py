from uuid import uuid4

from odoo.fields import Command

from odoo.addons.point_of_sale.tests.common import CommonPosTest


class KitchenCommon(CommonPosTest):
    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.pos_config_usd
        cls.food, cls.drinks = cls.env['pos.category'].create([{'name': "Food"}, {'name': "Drinks"}])
        cls.pizza_category = cls.env['pos.category'].create({'name': "Pizza", 'parent_id': cls.food.id})
        cls.burger, cls.pizza, cls.cola, cls.bag = cls.env['product.product'].create([
            {'name': name, 'available_in_pos': True, 'list_price': 10, 'taxes_id': False,
             'pos_categ_ids': [Command.set(category.ids)]}
            for name, category in (
                ("Burger", cls.food), ("Pizza", cls.pizza_category), ("Cola", cls.drinks),
                ("Bag", cls.env['pos.category']))
        ])
        cls.kitchen = cls.create_screen("Kitchen", category_ids=cls.food)
        cls.todo, cls.preparing, cls.ready, cls.served = cls.kitchen.stage_ids
        cls.set_up_config()
        cls.config.open_ui()
        cls.session = cls.config.current_session_id

    @classmethod
    def set_up_config(cls):
        """ Settings of the Point of Sale, before its session is opened. """

    @classmethod
    def create_screen(cls, name, category_ids=None, **values):
        return cls.env['om.pos.kitchen.screen'].create({
            'name': name,
            'company_id': cls.config.company_id.id,
            'config_ids': [Command.set(cls.config.ids)],
            'category_ids': [Command.set(category_ids.ids if category_ids else [])],
            **values,
        })

    # -- what the Point of Sale sends -------------------------------------

    def line_vals(self, product, qty=1, **values):
        return {
            'uuid': str(uuid4()), 'product_id': product.id, 'qty': qty, 'price_unit': 10, 'discount': 0,
            'price_subtotal': 10 * qty, 'price_subtotal_incl': 10 * qty, 'name': product.name,
            'full_product_name': product.name, 'tax_ids': [], **values,
        }

    def sync(self, order=None, **values):
        """ Synchronise an order like the Point of Sale does, up to the end of the request. """
        vals = {
            'uuid': order.uuid if order else str(uuid4()),
            'session_id': self.session.id, 'state': 'draft', 'amount_paid': 0, 'amount_return': 0,
            'amount_tax': 0, 'amount_total': sum(order.lines.mapped('price_subtotal_incl')) if order else 0,
            'company_id': self.config.company_id.id, 'user_id': self.env.uid,
            'lines': [], 'payment_ids': [], **values,
        }
        result = self.env['pos.order'].sync_from_ui([vals])
        self.end_request()
        return self.env['pos.order'].browse(result['pos.order'][0]['id'])

    def end_request(self):
        self.env.cr.flush()
        self.env.invalidate_all()

    def send(self, order, quantities=None):
        """ The Order button: one preparation order for what was added, less on the old ones for the rest. """
        added = []
        for line in order.lines:
            diff = (quantities or {}).get(line, line.qty) - sum(
                prep.quantity - prep.cancelled for prep in line.prep_line_ids)
            if diff > 0:
                added.append(Command.create({
                    'uuid': str(uuid4()), 'product_id': line.product_id.id, 'quantity': diff, 'cancelled': 0,
                    'pos_order_line_id': line.id,
                    'attribute_value_ids': [Command.set(line.attribute_value_ids.ids)],
                }))
            for prep in line.prep_line_ids.sorted('id', reverse=True):
                less = min(prep.quantity - prep.cancelled, max(-diff, 0))
                prep.cancelled += less
                diff += less
        commands = [Command.create({'uuid': str(uuid4()), 'prep_line_ids': added})] if added else []
        return self.sync(order, prep_order_ids=commands)

    def new_order(self, *lines, send=True, **values):
        line_commands = [Command.create(self.line_vals(*line)) for line in lines]
        total = sum(command[2]['price_subtotal_incl'] for command in line_commands)
        order = self.sync(lines=line_commands, amount_total=total, **values)
        return self.send(order) if send else order

    def pay(self, order, **values):
        total = sum(order.lines.mapped('price_subtotal_incl'))
        return self.sync(order, state='paid', amount_total=total, amount_paid=total, payment_ids=[Command.create({
            'uuid': str(uuid4()), 'amount': total, 'name': '2026-01-01 10:00:00',
            'payment_method_id': self.bank_payment_method.id,
        })], **values)

    def refund(self, order, line, qty):
        self.sync(is_refund=True, amount_total=-10 * qty, lines=[Command.create(
            self.line_vals(line.product_id, -qty, refunded_orderline_id=line.id))])
        refund = self.env['pos.order'].search([('is_refund', '=', True)], order='id desc', limit=1)
        return self.pay(refund)

    # -- what the kitchen sees --------------------------------------------

    def dishes(self, screen=None, order=None):
        """ [(dish, quantity, cancelled, stage)] of the open cards """
        tickets = (screen or self.kitchen).get_board()['tickets']
        if order:
            ids = self.env['om.pos.kitchen.ticket'].search([('order_id', '=', order.id)]).ids
            tickets = [ticket for ticket in tickets if ticket['id'] in ids]
        stages = {stage.id: stage.name for stage in (screen or self.kitchen).stage_ids}
        return [
            (line['name'], line['quantity'], line['cancelled'], stages[line['stage_id']])
            for ticket in tickets for line in ticket['lines']
        ]

    def line_of(self, product, order=None, screen=None):
        domain = [('product_id', '=', product.id), ('screen_id', '=', (screen or self.kitchen).id)]
        if order:
            domain.append(('ticket_id.order_id', '=', order.id))
        return self.env['om.pos.kitchen.line'].search(domain)

    def move(self, lines, stage, screen=None):
        result = (screen or self.kitchen).move_lines([[line.id, line.stage_id.id, stage.id] for line in lines])
        self.end_request()
        return result
