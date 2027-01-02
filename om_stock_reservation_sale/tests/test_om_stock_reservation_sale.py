from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.om_stock_reservation.tests.test_om_stock_reservation import ReservationCommon


@tagged('post_install', '-at_install')
class TestOmStockReservationSale(ReservationCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.seller = new_test_user(
            cls.env, login='reservation_seller', groups='sales_team.group_sale_salesman',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.web_team, cls.shop_team = cls.env['crm.team'].create([
            {'name': 'Web', 'company_id': False}, {'name': 'Shop', 'company_id': False}])

    def _quotation(self, partner, quantity, product=None, **kwargs):
        return self.env['sale.order'].create({
            'partner_id': partner.id, 'warehouse_id': self.warehouse.id, 'user_id': self.seller.id,
            'order_line': [Command.create({
                'product_id': (product or self.desk).id, 'product_uom_qty': quantity, 'price_unit': 10})],
            **kwargs})

    def _hold_quotation(self, order, quantity=None, user=None, **kwargs):
        wizard = self.env['om.stock.reservation.sale.hold'].with_user(user or self.seller).create(
            {'order_id': order.id, **kwargs})
        if quantity is not None:
            wizard.line_ids.quantity = quantity
        wizard.action_confirm()
        return order.sudo().om_reservation_hold_ids

    def _reserved_by(self, order):
        return sum(self.env['stock.move'].search([
            ('reference_ids', 'in', order.stock_reference_ids.ids), ('location_id', 'child_of', self.stock.id),
        ]).move_line_ids.mapped('quantity_product_uom'))

    def test_hold_then_confirm(self):
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 6)
        hold = self._hold_quotation(order)
        self.assertEqual((hold.quantity_left, hold.state, hold.user_id), (6, 'active', self.seller))
        self.assertTrue(order.om_reservation_hold_until)
        self.assertEqual(self.desk.free_qty, 4)
        self.assertEqual(order.order_line.free_qty_today, 10, "Its own stock is free for the quotation")
        other = self._quotation(self.anna, 8)
        other.action_confirm()
        self.assertEqual(self._reserved_by(other), 4, "Another order of the same customer cannot take it")
        order.with_user(self.seller).action_confirm()
        self.assertEqual(self._reserved_by(order), 6)
        self.assertEqual((hold.quantity_left, hold.state), (0, 'used'))
        self.assertFalse(order.om_reservation_hold_until)
        self._check_quants()

    def test_confirm_without_gap(self):
        """ The order gets the held stock although another one waits for it, whatever the reservation method. """
        for method in ('at_confirm', 'manual', 'by_date'):
            with self.subTest(method=method):
                product = self.env['product.product'].create({'name': method, 'is_storable': True})
                self._add_stock(product, 10)
                order = self._quotation(self.anna, 10, product=product)
                hold = self._hold_quotation(order, 7)
                waiting = self._delivery(self.bert, 10, product=product)
                self.assertEqual(self._reserved(waiting), 3)
                self.warehouse.out_type_id.reservation_method = method
                order.action_confirm()
                self.assertEqual((self._reserved_by(order), self._reserved(waiting)), (7, 3))
                self.assertEqual(hold.state, 'used')
                self.warehouse.out_type_id.reservation_method = 'at_confirm'
                self._check_quants(product)

    def test_confirm_two_steps(self):
        self.warehouse.delivery_steps = 'pick_ship'
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 6)
        hold = self._hold_quotation(order)
        self._delivery(self.bert, 10)
        order.action_confirm()
        self.assertEqual((self._reserved_by(order), hold.state), (6, 'used'))
        self._check_quants()

    def test_confirm_take_or_buy(self):
        """ A route that buys what is not in stock does not buy what is held for the order. """
        supplier = self.env['res.partner'].create({'name': 'Supplier'})
        rule = self.warehouse.delivery_route_id.rule_ids.filtered(
            lambda rule: rule.location_src_id == self.stock)
        rule.procure_method = 'mts_else_mto'
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 6)
        self._hold_quotation(order)
        bought = []
        procurement = type(self.env['stock.rule']).run

        def run(records, procurements, **kwargs):
            bought.extend(p.product_qty for p in procurements if p.location_id == self.stock)
            return procurement(records, [p for p in procurements if p.location_id != self.stock], **kwargs)

        with patch.object(type(self.env['stock.rule']), 'run', run):
            order.action_confirm()
            self.assertEqual(sum(bought), 0)
            self._hold_quotation(self._quotation(supplier, 3))
            self._quotation(self.bert, 4).action_confirm()
            self.assertEqual(sum(bought), 3, "4 in stock, 3 of them held for somebody else")

    def test_cancel_and_delete(self):
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 10)
        hold = self._hold_quotation(order)
        waiting = self._delivery(self.bert, 6)
        order.with_user(self.seller)._action_cancel()
        self.assertEqual((hold.state, self._reserved(waiting)), ('released', 6))
        order = self._quotation(self.anna, 4)
        hold = self._hold_quotation(order)
        order.unlink()
        self.assertEqual((hold.state, hold.quantity_left), ('released', 0))

    def test_quotation_changes(self):
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 8)
        hold = self._hold_quotation(order)
        order.order_line.product_uom_qty = 5
        self.assertEqual((hold.quantity_left, hold.state), (5, 'active'))
        order.order_line.product_uom_qty = 9
        self.assertEqual(hold.quantity_left, 5)
        self._hold_quotation(order, 7)
        self.assertEqual(hold.quantity_left, 7)
        self.assertEqual(len(order.om_reservation_hold_ids), 1)
        order.partner_id = self.bert
        self.assertEqual(hold.partner_id, self.bert)
        order.order_line.product_id = self.chair
        self.assertEqual(hold.state, 'released')

    def test_expired_hold_is_not_used(self):
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 8)
        hold = self._hold_quotation(order)
        later = fields.Datetime.now() + timedelta(days=4)
        with patch.object(fields.Datetime, 'now', lambda: later):
            self._delivery(self.bert, 10)
            order.action_confirm()
        self.assertEqual(hold.state, 'expired')
        self.assertEqual(self._reserved_by(order), 0)
        self.assertIn('no longer held', ''.join(order.message_ids.mapped('body')))

    def test_rights(self):
        self._add_stock(self.desk, 10)
        order = self._quotation(self.anna, 8)
        other_seller = new_test_user(
            self.env, login='other_seller', groups='sales_team.group_sale_salesman',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        with self.assertRaises(AccessError):
            self._hold_quotation(order, user=other_seller)
        hold = self._hold_quotation(order)
        with self.assertRaises(AccessError):
            order.with_user(other_seller).action_om_reservation_release()
        with self.assertRaises(AccessError):
            hold.with_user(self.seller).action_release()
        self.assertFalse(self.Hold.with_user(other_seller).search([('id', '=', hold.id)]))
        self.assertTrue(self.Hold.with_user(self.seller).search([('id', '=', hold.id)]))
        with self.assertRaises(UserError):
            self._hold_quotation(order, date_expiry=fields.Datetime.now() + timedelta(days=90))
        with self.assertRaises(UserError):
            self._hold_quotation(order, 9)
        order.with_user(self.seller).action_om_reservation_release()
        self.assertEqual(hold.state, 'released')

    def test_wizard_proposes_what_is_free(self):
        self._add_stock(self.desk, 10)
        self._delivery(self.bert, 3)
        order = self._quotation(self.anna, 5)
        order.order_line = [Command.create({'product_id': self.desk.id, 'product_uom_qty': 5}),
                            Command.create({'product_id': self.env['product.product'].create(
                                {'name': 'Advice', 'type': 'service'}).id})]
        action = order.with_user(self.seller).action_om_reservation_hold()
        form = Form.from_action(self.env(user=self.seller), action)
        self.assertEqual([line['quantity'] for line in form.line_ids._records], [5, 2])
        form.save().action_confirm()
        self.assertEqual(sum(order.om_reservation_hold_ids.mapped('quantity_left')), 7)
        self.assertEqual(self.desk.free_qty, 0)

    def test_keep_back_for_a_team(self):
        self._add_stock(self.desk, 10)
        self._keep(6, team_ids=[Command.set(self.web_team.ids)])
        self.assertEqual(self.desk.free_qty, 10)
        shop = self._quotation(self.anna, 8, team_id=self.shop_team.id)
        self.assertEqual(shop.order_line.free_qty_today, 4)
        shop.action_confirm()
        self.assertEqual(self._reserved_by(shop), 4)
        web = self._quotation(self.bert, 5, team_id=self.web_team.id)
        self.assertEqual(web.order_line.free_qty_today, 6)
        hold = self._hold_quotation(web)
        self.assertEqual(hold.quantity_left, 5)
        web.action_confirm()
        self.assertEqual(self._reserved_by(web), 5)

    def test_rules_team_and_value(self):
        self.env['om.stock.reservation.rule'].create([
            {'name': 'Web', 'points': 5, 'team_ids': [Command.set(self.web_team.ids)]},
            {'name': 'Large', 'points': 10, 'amount_min': 70},
        ])
        self.warehouse.om_reservation_sharing = 'priority'
        small = self._quotation(self.anna, 6, team_id=self.shop_team.id)
        web = self._quotation(self.bert, 6, team_id=self.web_team.id)
        large = self._quotation(self.carl, 8, team_id=self.shop_team.id)
        (small | web | large).action_confirm()
        self._add_stock(self.desk, 12)
        self.env['stock.rule']._run_scheduler_tasks(company_id=self.company.id)
        self.assertEqual([self._reserved_by(order) for order in (small, web, large)], [0, 4, 8])
