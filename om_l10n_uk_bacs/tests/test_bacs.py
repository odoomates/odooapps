from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_uk_bacs import bacs


class TestStandard18(TransactionCase):

    def values(self, **extra):
        return {
            'serial': '000001', 'sun': '123456', 'work': 'daily',
            'created': date(2026, 3, 13), 'processing': date(2026, 3, 16), 'expires': date(2026, 3, 17),
            'sort_code': '309457', 'account': '12345678', 'user_name': 'Thames Valley Builders Ltd',
            'narrative': 'BATCH/OUT/2026/00001', 'file_number': 1,
            'payments': [
                {'sort_code': '601613', 'account': '31926819', 'pence': 60000, 'reference': 'INV 301',
                 'name': 'Henley Joinery'},
                {'sort_code': '102015', 'account': '30093459', 'pence': 12345, 'reference': 'Bill/2026/7',
                 'name': 'Bois Durand & Fils, Ltd'},
            ],
            **extra,
        }

    def test_layout(self):
        """ Labels of 80 characters, data records of 100: the credits in pence (code 99), the contra (code 17)
        debiting the company with the total, the totals and counts in UTL1. """
        records = bacs.Standard18(self.values()).render().decode('ascii').split('\r\n')[:-1]
        self.assertEqual([record[:4] for record in records[:4]], ['VOL1', 'HDR1', 'HDR2', 'UHL1'])
        self.assertEqual([record[:4] for record in records[-3:]], ['EOF1', 'EOF2', 'UTL1'])
        self.assertTrue(all(len(record) == 80 for record in records[:4] + records[-3:]))
        credit, other, contra = records[4:7]
        self.assertTrue(all(len(record) == 100 for record in (credit, other, contra)))
        self.assertEqual(credit[:14], '60161331926819')
        self.assertEqual(credit[15:17], '99')
        self.assertEqual(credit[17:31], '30945712345678')
        self.assertEqual(credit[35:46], '00000060000')
        self.assertEqual(credit[64:82], 'INV 301           ')
        self.assertEqual(credit[82:100], 'HENLEY JOINERY    ')
        # characters outside the Bacs set become spaces
        self.assertEqual(other[82:100], 'BOIS DURAND & FILS')
        self.assertEqual(other[64:82], 'BILL/2026/7       ')
        self.assertEqual((contra[15:17], contra[35:46], contra[64:82].strip()), ('17', '00000072345', 'CONTRA'))
        self.assertEqual(records[3][4:10], ' 26075')
        self.assertEqual(records[-1][4:30], '0000000072345' * 2)
        self.assertEqual(records[-1][37:44], '0000002')
        self.assertIn('123456', records[0])

    def test_faster_payments_work_code(self):
        uhl1 = bacs.Standard18(self.values(work='fps')).render().decode().split('\r\n')[3]
        self.assertEqual(uhl1[28:37], '2 FPS    ')


@tagged('post_install', '-at_install')
class TestBacsBatch(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('gb')
    def setUpClass(cls):
        super().setUpClass()
        cls.bank = cls.company_data['default_journal_bank']
        cls.bank.write({
            'om_bacs_sun': '123456',
            'bank_account_id': cls.env['res.partner.bank'].create({
                'account_number': '12345678', 'clearing_number': '309457',
                'partner_id': cls.env.company.partner_id.id}).id,
        })
        cls.method = cls.bank.outbound_payment_method_line_ids.filtered(lambda line: line.code == 'om_bacs_ct')
        cls.partner_a.bank_ids = [Command.create({'account_number': 'GB29NWBK60161331926819',
                                                  'allow_out_payment': True})]
        cls.partner_b.bank_ids = [Command.create({'account_number': 'FR7630006000011234567890189',
                                                  'allow_out_payment': True})]

    def _batch(self, *partners):
        payments = self.env['account.payment']
        for partner in partners:
            bill = self.init_invoice('in_invoice', partner=partner, amounts=[250.5], taxes=[],
                                     invoice_date='2026-03-01', post=True)
            payments |= self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=bill.ids).create({
                    'journal_id': self.bank.id, 'payment_date': date(2026, 3, 13),
                    'payment_method_line_id': self.method.id,
                })._create_payments()
        action = payments.action_create_batch_payment()
        return self.env['account.batch.payment'].browse(action['res_id'])

    def test_method_on_the_bank_journal(self):
        self.assertTrue(self.method)
        self.assertTrue(self.bank.om_bacs_enabled)

    def test_batch_writes_the_file(self):
        batch = self._batch(self.partner_a)
        self.assertFalse(batch.layout_id)
        # a Wednesday ahead: Bacs processes the file on the date of the batch
        batch.date = date(2030, 1, 2)
        batch.action_validate_batch()
        self.assertEqual(batch.state, 'sent')
        content = batch.export_file.content.decode('ascii')
        records = content.split('\r\n')
        self.assertEqual(records[4][:14], '60161331926819')
        self.assertEqual(records[4][35:46], '00000025050')
        self.assertEqual(records[3][4:10], ' 30002')
        self.assertTrue(batch.om_bacs_serial)

    def test_problems_listed_before_posting(self):
        batch = self._batch(self.partner_b)
        with self.assertRaisesRegex(UserError, 'sort code'):
            batch.action_validate_batch()
        self.assertEqual(batch.state, 'draft')
        self.bank.om_bacs_sun = False
        with self.assertRaisesRegex(UserError, 'Service User Number'):
            batch.action_validate_batch()
