from datetime import date

from odoo import Command
from odoo.tests import tagged

from odoo.addons.om_whatsapp_bot.tests.common import BotCase


@tagged('post_install', '-at_install')
class TestBotAccount(BotCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eve = cls.env['res.partner'].create({'name': 'Eve', 'phone': '+32470999999'})
        cls.bot.start_step_id = cls._step('Invoices', kind='document', document_kind='invoice', next_step_id=cls.end.id)

    def _invoice(self, partner, post=True, move_type='out_invoice', price=100):
        invoice = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': date(2026, 12, 1),
            'invoice_date_due': date(2026, 12, 31),
            'invoice_line_ids': [Command.create({'name': 'Chair', 'price_unit': price, 'tax_ids': False})]})
        if post:
            invoice.action_post()
        return invoice

    def test_invoices(self):
        """ The posted invoices of the customer: no draft, no vendor bill,
        none of somebody else. """
        mine = self._invoice(self.alice)
        others = self._invoice(self.eve)
        self._invoice(self.alice, post=False)
        bill = self._invoice(self.alice, move_type='in_invoice')
        self._receive('Hi')
        text = self._said()[0]
        self.assertIn(mine.name, text)
        self.assertIn('To Pay', text)
        self.assertIn('Due on 12/31/2026', text)
        self.assertIn(f'/my/invoices/{mine.id}?access_token=', text)
        for other in others | bill:
            self.assertNotIn(other.name, '\n'.join(self._said()))
        self._receive('menu')
        self._receive('x', incoming={'tap': f'omb:d:invoice:{others.id}'})
        self.assertNotIn(others.name, '\n'.join(self._said()))

    def test_same_number(self):
        invoice = self._invoice(self.alice)
        self.eve.phone = self.NUMBER
        other = self._invoice(self.eve)
        for text in ('Hi', invoice.name, other.name, '1'):
            self._receive(text)
        said = '\n'.join(self._said())
        self.assertFalse(invoice.name in said or other.name in said or '/my/' in said)
        self.assertEqual(self._conversation().state, 'person')

    def test_paid(self):
        invoice = self._invoice(self.alice)
        invoice.payment_state = 'paid'
        step = self.bot.start_step_id.with_context(lang='en_US')
        self.assertIn(' - Paid - ', step._document_values(invoice)['description'])
        self.assertEqual(step._document_values(invoice)['lines'], [])
