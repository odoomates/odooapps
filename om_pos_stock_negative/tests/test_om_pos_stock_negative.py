from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.pos_stock.tests.common import CommonPosStockTest

from ..models.om_stock_negative import OmStockNegative
from ..models.pos_order import PosOrder


@tagged('post_install', '-at_install')
class TestOmPosStockNegative(CommonPosStockTest):
    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.pos_config_usd
        cls.location = cls.config.picking_type_id.default_location_src_id
        cls.product, cls.other_product = cls.env['product.product'].create([
            {'name': name, 'is_storable': True, 'available_in_pos': True, 'list_price': 10,
             'taxes_id': [Command.clear()]}
            for name in ('Water', 'Juice')
        ])
        cls.env.company.om_negative_policy = 'block'
        cls.env['stock.quant']._update_available_quantity(cls.product, cls.location, 5)
        cls.Log = cls.env['om.stock.negative.log']

    def _sell(self, lines, **order_data):
        return self.create_backend_pos_order({
            'line_data': [{'product_id': product.id, 'qty': quantity} for product, quantity in lines],
            'order_data': order_data,
            'payment_data': [{
                'payment_method_id': self.cash_payment_method.id, 'amount': sum(qty for _p, qty in lines) * 10}],
        })[0]

    def _quantity(self, product=None):
        stock, _kits = self.config._om_negative_get_stock(product or self.product)
        return stock[product or self.product]['quantity']

    def _logs(self):
        return self.Log.search([('product_id', 'in', (self.product | self.other_product).ids)], order='id')

    def test_real_time_order_is_never_lost(self):
        self.env.company.point_of_sale_update_stock_quantities = 'real'
        order = self._sell([(self.product, 8)])
        self.assertEqual(order.state, 'paid')
        self.assertEqual(order.picking_ids.state, 'done')
        self.assertEqual(self._quantity(), -3)
        self.assertRecordValues(self._logs(), [{
            'document_model': 'pos.order', 'document_id': order.id, 'quantity_needed': 8,
            'quantity_on_hand': 5, 'quantity_missing': 3, 'policy': 'block', 'result': 'not_enforced'}])
        overridden = self._sell([(self.product, 1)], om_negative_override='The Manager')
        self.assertRecordValues(self._logs()[1], [{
            'document_id': overridden.id, 'quantity_missing': 1, 'result': 'overridden', 'reason': 'The Manager'}])

    def test_closing_is_never_blocked(self):
        self.env.company.point_of_sale_update_stock_quantities = 'closing'
        self._sell([(self.product, 4)])
        self.assertEqual(self._quantity(), 1, "The stock of the paid order is taken off before the closing")
        self.assertFalse(self._logs())
        order = self._sell([(self.product, 4)])
        self.assertEqual(self._quantity(), -3)
        self.assertRecordValues(self._logs(), [{
            'document_id': order.id, 'quantity_needed': 4, 'quantity_on_hand': 1, 'quantity_missing': 3,
            'result': 'not_enforced'}])
        session = self.config.current_session_id
        session.close_session_from_ui()
        self.assertEqual(session.state, 'closed')
        self.assertEqual(session.picking_ids.mapped('state'), ['done'])
        self.assertEqual(self._quantity(), -3)
        self.assertEqual(len(self._logs()), 1, "What was logged with the order is not logged again at the closing")

    def test_closing_logs_a_new_shortage(self):
        self.env.company.point_of_sale_update_stock_quantities = 'closing'
        self._sell([(self.product, 4)])
        self.env['stock.quant']._update_available_quantity(self.product, self.location, -3)
        session = self.config.current_session_id
        session.close_session_from_ui()
        self.assertEqual(session.state, 'closed')
        self.assertRecordValues(self._logs(), [{
            'document_model': 'stock.picking', 'document_id': session.picking_ids.id, 'quantity_missing': 2,
            'result': 'not_enforced'}])

    def test_failing_check_keeps_the_paid_order(self):
        self.env.company.point_of_sale_update_stock_quantities = 'closing'
        with patch.object(PosOrder, '_om_negative_log', side_effect=ValueError), self.assertLogs(level='ERROR'):
            order = self._sell([(self.product, 8)])
        self.assertEqual(order.state, 'paid')
        session = order.session_id
        with patch.object(OmStockNegative, '_create_logs', side_effect=ValueError), self.assertLogs(level='ERROR'):
            session.close_session_from_ui()
        self.assertEqual(session.state, 'closed')
        self.assertEqual(session.picking_ids.state, 'done')
        self.env.company.point_of_sale_update_stock_quantities = 'real'
        with patch.object(OmStockNegative, '_create_logs', side_effect=ValueError), self.assertLogs(level='ERROR'):
            order = self._sell([(self.product, 8)])
        self.assertEqual(order.state, 'paid')
        self.assertEqual(order.picking_ids.state, 'done')

    def test_refund_brings_stock_back(self):
        self.env.company.point_of_sale_update_stock_quantities = 'real'
        self.env['stock.quant']._update_available_quantity(self.product, self.location, -9)
        self._sell([(self.product, -2)])
        self.assertEqual(self._quantity(), -2)
        self.assertFalse(self._logs())

    def test_stock_for_the_screen(self):
        ids = (self.product | self.other_product | self.ten_dollars_no_tax.product_variant_id).ids
        data = self.config.om_negative_get_stock(ids)
        self.assertEqual(data['products'].keys(), {self.product.id, self.other_product.id}, "Only storable products")
        self.assertEqual(data['products'][self.product.id], {
            'name': 'Water', 'unit': self.product.uom_id.name, 'quantity': 5, 'tolerance': 0, 'policy': 'block'})
        self.product.om_negative_policy = 'allow'
        self.assertEqual(self.config.om_negative_get_stock(ids)['products'][self.product.id]['policy'], 'allow')
        self.config.om_negative_policy = 'warn'
        self.assertEqual(self.config.om_negative_get_stock(ids)['products'][self.product.id]['policy'], 'warn')
        exception = self.env['om.stock.negative.exception'].create({
            'name': 'Go-live', 'date_end': fields.Date.context_today(self.product)})
        self.assertEqual(self.config.om_negative_get_stock(ids)['products'][self.product.id]['policy'], 'allow')
        exception.date_end -= timedelta(days=1)
        self.assertEqual(self.config.om_negative_get_stock(ids)['products'][self.product.id]['policy'], 'warn')

    def test_policy_of_the_pos_for_its_transfers(self):
        self.env.company.point_of_sale_update_stock_quantities = 'real'
        self.config.om_negative_policy = 'allow'
        self._sell([(self.product, 8)])
        self.assertFalse(self._logs())
        self.config.om_negative_policy = 'warn'
        self._sell([(self.product, 1)])
        self.assertRecordValues(self._logs(), [{'policy': 'warn', 'result': 'warned'}])

    def test_kit(self):
        if 'mrp.bom' not in self.env:
            self.skipTest("Manufacturing is not installed")
        kit = self.env['product.product'].create({
            'name': 'Pack', 'is_storable': True, 'available_in_pos': True, 'list_price': 10,
            'taxes_id': [Command.clear()]})
        self.env['mrp.bom'].create({
            'product_tmpl_id': kit.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 2,
            'bom_line_ids': [
                Command.create({'product_id': self.product.id, 'product_qty': 4}),
                Command.create({'product_id': self.other_product.id, 'product_qty': 2}),
            ],
        })
        data = self.config.om_negative_get_stock(kit.ids)
        self.assertEqual(dict(data['kits'][kit.id]), {self.product.id: 2, self.other_product.id: 1})
        self.assertNotIn(kit.id, data['products'])
        self.env.company.point_of_sale_update_stock_quantities = 'closing'
        self._sell([(kit, 3)])
        self.assertEqual(self._quantity(), -1)
        self.assertEqual(self._logs().mapped(lambda log: (log.product_id, log.quantity_missing)), [
            (self.product, 1), (self.other_product, 3)])
