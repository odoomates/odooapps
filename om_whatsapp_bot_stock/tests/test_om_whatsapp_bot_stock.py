from odoo import Command
from odoo.tests import tagged

from odoo.addons.om_whatsapp_bot.tests.common import BotCase


@tagged('post_install', '-at_install')
class TestBotStock(BotCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eve = cls.env['res.partner'].create({'name': 'Eve', 'phone': '+32470999999'})
        cls.product = cls.env['product.product'].create({'name': 'Chair', 'is_storable': True})
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.bot.start_step_id = cls._step(
            'Deliveries', kind='document', document_kind='delivery', next_step_id=cls.end.id)

    def _picking(self, partner, code='out'):
        picking_type = self.warehouse[f'{code}_type_id']
        picking = self.env['stock.picking'].create({
            'partner_id': partner.id, 'picking_type_id': picking_type.id,
            'move_ids': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1})]})
        picking.action_confirm()
        return picking

    def test_deliveries(self):
        mine, others, receipt = self._picking(self.alice), self._picking(self.eve), self._picking(self.alice, 'in')
        self._receive('Hi')
        said = '\n'.join(self._said())
        self.assertIn(mine.name, said)
        self.assertIn('Planned', said)
        self._receive('x', incoming={'tap': f'omb:d:delivery:{others.id}'})
        said = '\n'.join(self._said())
        self.assertFalse(others.name in said or receipt.name in said)

    def test_same_number(self):
        self.eve.phone = self.NUMBER
        pickings = self._picking(self.alice) | self._picking(self.eve)
        for text in ('Hi', *pickings.mapped('name'), '1'):
            self._receive(text)
        self.assertFalse([name for name in pickings.mapped('name') if name in '\n'.join(self._said())])

    def test_gift(self):
        """ Eve orders a chair for Alice: Eve sees the delivery, Alice does
        not see the order of Eve. """
        if 'sale_id' not in self.env['stock.picking']._fields:
            self.skipTest("without orders")
        order = self.env['sale.order'].create({
            'partner_id': self.eve.id, 'partner_shipping_id': self.alice.id,
            'order_line': [Command.create({'product_id': self.product.id})]})
        order.action_confirm()
        self.assertEqual(order.picking_ids.partner_id, self.alice)
        self._receive('Hi')
        self.assertEqual(self._said(), ['We found nothing for you.', 'Bye'])
        self._receive('Hi', number=self.eve.phone)
        self.assertIn(order.picking_ids.name, self._said(self.eve.phone)[0])
