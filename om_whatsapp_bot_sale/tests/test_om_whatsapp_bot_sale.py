import re
from unittest.mock import patch

from odoo import Command
from odoo.tests import new_test_user, tagged

from odoo.addons.om_whatsapp_bot.tests.common import BotCase


@tagged('post_install', '-at_install')
class TestBotSale(BotCase):
    """ A customer sees their own orders, and never the ones of somebody
    else. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({'name': 'Chair', 'list_price': 100, 'taxes_id': False})
        cls.eve = cls.env['res.partner'].create({'name': 'Eve', 'phone': '+32470999999', 'email': 'eve@example.com'})
        cls.orders = cls._step('Orders', kind='document', document_kind='order', text='Which order?',
                               next_step_id=cls.end.id)
        cls.bot.start_step_id = cls.orders
        cls.alice_order = cls._order(cls.alice)
        cls.eve_orders = cls._order(cls.eve) | cls._order(cls.eve)

    @classmethod
    def _order(cls, partner, state='sale', **values):
        order = cls.env['sale.order'].create({
            'partner_id': partner.id, 'order_line': [Command.create({'product_id': cls.product.id})], **values})
        order.state = state
        return order

    def _all(self, number=BotCase.NUMBER):
        return '\n'.join(self._said(number))

    def _assert_nothing(self, number=BotCase.NUMBER):
        said = self._all(number)
        for order in self.env['sale.order'].search([]):
            self.assertNotIn(order.name, said)
        self.assertNotIn('/my/orders', said)

    def test_one_order(self):
        self._receive('Hi')
        text = self._said()[0]
        self.assertIn(self.alice_order.name, text)
        self.assertIn('Confirmed - $\xa0100.00', text)
        self.assertIn(f'/my/orders/{self.alice_order.id}?access_token={self.alice_order.access_token}', text)
        self.assertEqual(self._said()[1], 'Bye')
        for order in self.eve_orders:
            self.assertNotIn(order.name, self._all())

    def test_several_orders(self):
        """ One is chosen by its number or its name; the one of somebody
        else is not understood, also when WhatsApp sends its key back. """
        self._receive('Hi', number=self.eve.phone)
        first, last = self.eve_orders.sorted('id')
        self.assertEqual(self._said(self.eve.phone)[0].splitlines()[0], 'Which order?')
        self.assertIn(f'1. {last.name} - ', self._said(self.eve.phone)[0])
        self._receive(self.alice_order.name, number=self.eve.phone)
        self._receive('x', number=self.eve.phone, incoming={'tap': f'omb:d:order:{self.alice_order.id}'})
        self.assertNotIn(self.alice_order.name, self._all(self.eve.phone))
        self._receive(first.name.lower(), number=self.eve.phone)
        self.assertIn(f'*{first.name}*', self._said(self.eve.phone)[-2])
        # the order of Eve changes hands: the menu in her chat shows it no more
        first.partner_id = self.alice
        said = len(self._said(self.eve.phone))
        self._receive('x', number=self.eve.phone, incoming={'tap': f'omb:d:order:{first.id}'})
        self.assertNotIn(f'*{first.name}*', '\n'.join(self._said(self.eve.phone)[said:]))

    def test_forged_key(self):
        """ The key of an order of Eve in the chat of Alice. """
        self._order(self.alice)
        for order in self.eve_orders:
            self._receive('menu')
            self._receive('x', incoming={'tap': f'omb:d:order:{order.id}'})
            self.assertNotIn(order.name, self._all())
            # and without a conversation
            self._conversation().state = 'done'
            self._receive('x', incoming={'tap': f'omb:d:order:{order.id}'})
            self.assertNotIn(order.name, self._all())

    def test_same_number(self):
        """ Two contacts with one number: neither sees an order, a person
        takes over. """
        twin = self.env['res.partner'].create({'name': 'Twin', 'phone': self.NUMBER, 'email': 'twin@example.com'})
        twin_order = self._order(twin)
        for text in ('Hi', 'menu', self.alice_order.name, twin_order.name, '1'):
            self._receive(text)
        self._assert_nothing()
        self.assertEqual(self._conversation().state, 'person')
        self.assertFalse(self._conversation().partner_id)

    def test_second_contact_meanwhile(self):
        """ The number gets a second contact between the menu and the
        choice. """
        self._order(self.alice)
        self._receive('Hi')
        said = len(self._said())
        self.env['res.partner'].create({'name': 'Twin', 'phone': self.NUMBER})
        self._receive('1')
        self.assertNotIn('/my/orders', '\n'.join(self._said()[said:]))

    def test_same_number_with_code(self):
        """ Two contacts with one number: each sees their own orders, with
        the code mailed to them. """
        self.bot.identity_check = 'number_code'
        twin = self.env['res.partner'].create({'name': 'Twin', 'phone': self.NUMBER, 'email': 'twin@example.com'})
        twin_order = self._order(twin)
        self._receive('Hi')
        self._receive('eve@example.com')
        self._assert_nothing()
        for partner, own, other in ((twin, twin_order, self.alice_order), (self.alice, self.alice_order, twin_order)):
            self._receive('menu')
            before = len(self._said())
            self._receive(partner.email)
            mail = self.env['mail.mail'].search([], order='id desc', limit=1)
            self.assertEqual(mail.email_to, partner.email)
            self._receive(re.search(r'\b(\d{6})\b', mail.body_html).group(1))
            said = '\n'.join(self._said()[before:])
            self.assertIn(own.name, said)
            self.assertNotIn(other.name, said)
        # three codes were asked for in this hour: a person has a look at the fourth
        self._receive('menu')
        self.assertEqual(self._conversation().state, 'person')
        # the next conversation asks again: the phone may be in other hands
        self._chat()._give_back()
        self._later(hours=2)
        self._receive('menu')
        self.assertIn('email address', self._said()[-1])

    def test_unknown_number(self):
        self._receive('Hi', number='+32470555555')
        self._assert_nothing('+32470555555')
        self.assertEqual(self._conversation('+32470555555').state, 'person')
        self.orders.unknown_step_id = self.end
        self._receive('Hi', number='+32470555556')
        self.assertEqual(self._said('+32470555556'), ['Bye'])

    def test_whose_orders(self):
        """ The ones of their addresses, not the ones of their company nor
        of a colleague, of another company of the database, nor drafts. """
        company = self.env['res.partner'].create({'name': 'ACME', 'is_company': True})
        self.alice.parent_id = company
        colleague = self.env['res.partner'].create({'name': 'Colleague', 'parent_id': company.id})
        address = self.env['res.partner'].create({'name': 'Home', 'type': 'delivery', 'parent_id': self.alice.id})
        mine = self.alice_order | self._order(address) | self._order(self.alice, 'sent')
        self._order(company)
        self._order(colleague)
        self._order(self.alice, 'draft')
        self._order(self.alice, 'cancel')
        self._order(self.eve, partner_invoice_id=self.alice.id, partner_shipping_id=self.alice.id)
        other = self.env['res.company'].create({'name': 'Other'})
        self.product.company_id = False
        elsewhere = self.env['sale.order'].with_company(other).create(
            {'partner_id': self.alice.id, 'company_id': other.id})
        elsewhere.state = 'sale'
        self._receive('Hi')
        offered = {int(item['key'].split(':')[-1]) for item in self._conversation().offered}
        self.assertEqual(offered, set(mine.ids))

    def test_none(self):
        self.alice_order.state = 'cancel'
        self._receive('Hi')
        self.assertEqual(self._said(), ['We found nothing for you.', 'Bye'])

    def test_pdf(self):
        self.orders.write({'document_pdf': True, 'document_link': False})
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf',
                          lambda report, name, ids: (f'{name} {ids}'.encode(), 'pdf')):
            self._receive('Hi')
        message = self._conversation().message_ids[0].message_id
        self.assertEqual(message.attachment_ids.name, f'{self.alice_order.name}.pdf')
        self.assertIn(str(self.alice_order.ids), bytes(message.attachment_ids.raw).decode())
        self.assertNotIn('/my/orders', self._all())

    def test_try_rights(self):
        """ The try-out shows a user the orders they may read, no more. """
        Try = self.env['om.whatsapp.bot.try']
        chat = Try.with_user(self.manager).create({'bot_id': self.bot.id, 'partner_id': self.alice.id})
        chat.action_restart()
        self.assertNotIn(self.alice_order.name, chat.transcript)
        seller = new_test_user(self.env, 'bot_seller',
                               groups='base.group_user,sales_team.group_sale_salesman_all_leads,'
                                                                'om_whatsapp_base.group_om_whatsapp_manager')
        chat = Try.with_user(seller).create({'bot_id': self.bot.id, 'partner_id': self.alice.id})
        chat.action_restart()
        self.assertIn(self.alice_order.name, chat.transcript)
