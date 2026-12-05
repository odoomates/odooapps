import csv
import io
import re
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tools.binary import BinaryBytes
from odoo.tools.misc import format_date

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.om_l10n_in_check_printing.models.indian_numbers import amount_to_words, group_indian

LAYOUT = 'om_account_check_printing.action_report_check'
MODULE = 'om_l10n_in_check_printing'


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestChequeIndia(AccountTestInvoicingCommon, HttpCase):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('in')
    def setUpClass(cls):
        super().setUpClass()
        cls.inr = cls.env.ref('base.INR')
        cls.bank = cls.company_data['default_journal_bank']
        cls.bank.check_manual_sequencing = True
        cls.bank.bank_account_id = cls.env['res.partner.bank'].create({
            'account_number': '30001234567',
            'partner_id': cls.env.company.partner_id.id,
        })
        cls.env.company.account_check_printing_layout = LAYOUT
        cls.check_method = cls.bank.outbound_payment_method_line_ids.filtered(
            lambda line: line.code == 'check_printing')
        cls.cts = cls.env.ref('%s.check_format_in_cts' % MODULE)
        cls.bank.check_format_id = cls.cts
        cls.payee = cls.env['res.partner'].create({'name': 'Malabar Traders'})

    def _pay(self, amount, pay_date=date(2026, 12, 5), **values):
        payment = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.payee.id,
            'amount': amount,
            'currency_id': self.inr.id,
            'date': pay_date,
            'journal_id': self.bank.id,
            'payment_method_line_id': self.check_method.id,
            **values,
        })
        payment.action_post()
        return payment

    def _html(self, payments, check_format=None):
        report = self.env.ref(LAYOUT).with_context(om_check_format_id=(check_format or self.cts).id)
        return report._render_qweb_html(report.report_name, payments.ids)[0].decode()

    def test_amount_in_words_lakh_crore_paise(self):
        self.assertEqual(amount_to_words(120000), 'Rupees One Lakh Twenty Thousand')
        self.assertEqual(self.cts._format_words(120000, self.inr), 'Rupees One Lakh Twenty Thousand Only')
        self.assertEqual(
            self.cts._format_words(12345678.5, self.inr),
            'Rupees One Crore Twenty Three Lakh Forty Five Thousand Six Hundred Seventy Eight and Fifty Paise Only')
        self.assertEqual(amount_to_words(1000000000), 'Rupees One Hundred Crore')
        self.assertEqual(amount_to_words(10101.01), 'Rupees Ten Thousand One Hundred One and One Paise')
        self.assertEqual(amount_to_words(0.75), 'Rupees Zero and Seventy Five Paise')
        self.assertEqual(amount_to_words(99.999), 'Rupees One Hundred')
        self.cts.write({'om_in_words_rupees': False, 'words_uppercase': True})
        self.assertEqual(self.cts._format_words(1500000, self.inr), 'FIFTEEN LAKH ONLY')
        # other currencies keep the words of the language
        usd = self.env.ref('base.USD')
        self.assertNotIn('Lakh', self.cts._format_words(120000, usd))

    def test_indian_grouping(self):
        self.assertEqual(group_indian(120000), '1,20,000.00')
        self.assertEqual(group_indian(12345678.9), '1,23,45,678.90')
        self.assertEqual(group_indian(999), '999.00')
        self.assertEqual(group_indian(1000), '1,000.00')
        self.assertEqual(group_indian(100000), '1,00,000.00')
        self.assertEqual(self.cts._format_amount(120000, self.inr), '**1,20,000.00**')
        self.cts.amount_with_currency = True
        self.assertEqual(self.cts._format_amount(120000, self.inr), '**%s1,20,000.00**' % self.inr.symbol)

    def test_cheque_print_date_boxes_crossing_bearer(self):
        payment = self._pay(120000)
        payment.print_checks()
        html = self._html(payment)
        # one box of 5 mm per digit of the date 05/12/2026
        boxes = re.findall(r'left: ([0-9.]+)mm; width: 5.00mm; text-align: center;">(\d)</span>', html)
        self.assertEqual(''.join(digit for _left, digit in boxes), '05122026')
        self.assertEqual([float(left) for left, _digit in boxes], [5.0 * index for index in range(8)])
        self.assertIn('**1,20,000.00**', html)
        self.assertIn('Rupees One Lakh Twenty Thousand Only', html)
        self.assertIn('A/C PAYEE', html)
        self.assertNotIn('NOT NEGOTIABLE', html)
        self.assertIn('border-top: 1.5px solid #000', html)  # or Bearer struck
        self.assertIn('text-indent: 20.00mm', html)

        bearer = self._pay(5000, om_in_crossing='ac_payee_nn', om_in_bearer='keep')
        html = self._html(bearer)
        self.assertIn('A/C PAYEE<br>NOT NEGOTIABLE', html.replace('<br/>', '<br>'))
        self.assertNotIn('border-top: 1.5px solid #000', html)

        uncrossed = self._pay(5000, om_in_crossing='none')
        html = self._html(uncrossed)
        self.assertNotIn('A/C PAYEE', html)
        self.assertNotIn('rotate(-30deg)', html)

    def test_pdf_per_layout(self):
        admin = self.env.ref('base.user_admin')
        report = self.env.ref('om_account_check_printing.action_report_check_test').with_user(admin)
        reports = self.env['ir.actions.report']
        if reports.get_pdf_engine_state(reports._get_pdf_engine(report)) == 'install':
            self.skipTest('the PDF engine is not installed')
        formats = self.env['account.check.format'].search([('om_in_cts', '=', True)])
        self.assertEqual(len(formats), 12)  # generic, 10 banks, A4 with stub
        self.assertEqual(len(formats.filtered('om_in_ifsc_prefix')), 10)
        for check_format in formats:
            self.assertEqual(check_format._get_page_size(),
                             (210.0, 297.0) if check_format.paper_size == 'a4' else (203.2, 93.2))
            session = self.authenticate(admin.login, admin.login)
            with MockRequest(report.env) as mock_request:
                mock_request.session = session
                pdf, report_type = report.with_context(
                    om_check_format_id=check_format.id, force_report_rendering=True,
                )._render_qweb_pdf(report.report_name, check_format.ids)
            self.assertEqual(report_type, 'pdf', check_format.name)
            self.assertTrue(pdf.startswith(b'%PDF'), check_format.name)

    def test_validity_on_the_stub(self):
        a4 = self.env.ref('%s.check_format_in_cts_a4' % MODULE)
        self.bank.check_format_id = a4
        payment = self._pay(75000)
        html = self._html(payment, a4)
        self.assertIn('present it by %s.' % format_date(self.env, date(2027, 3, 4)), html)
        self.assertEqual(payment.om_in_valid_until, date(2027, 3, 4))
        # no stub on the cheque leaf
        self.bank.check_format_id = self.cts
        self.assertNotIn('present it by', self._html(payment))

    def test_micr_band_kept_blank(self):
        line = self.cts.line_ids.filtered(lambda line: line.field == 'company')
        with self.assertRaises(ValidationError):
            line.y = 75.0
        with self.assertRaises(ValidationError):
            self.cts.copy().write({'print_micr': True, 'micr_font': BinaryBytes(b'AAAA', 'micr.ttf')})
        # other formats may print anywhere
        leaf = self.env.ref('om_account_check_printing.check_format_leaf')
        leaf.line_ids[:1].y = 85.0

    def test_journal_takes_the_format_of_its_bank(self):
        self.bank.check_format_id = False
        self.assertEqual(self.bank._get_check_format(), self.cts)
        self.bank.bank_account_id.clearing_number = 'HDFC0001234'
        self.assertEqual(self.bank._get_check_format(), self.env.ref('%s.check_format_in_cts_hdfc' % MODULE))

    def test_cheque_status(self):
        today = fields.Date.context_today(self.env['account.payment'])
        issued = self._pay(1000, pay_date=today)
        issued.print_checks()
        self.assertEqual(issued.om_in_cheque_status, 'issued')
        stale = self._pay(1000, pay_date=today - timedelta(days=100))
        stale.print_checks()
        self.assertEqual(stale.om_in_cheque_status, 'stale')
        void = self._pay(1000, pay_date=today)
        void.print_checks()
        void.action_void_check()
        self.assertEqual(void.om_in_cheque_status, 'void')

        wizard = self.env['om.l10n.in.cheque.register'].create({
            'date_from': today - timedelta(days=200), 'date_to': today, 'journal_ids': self.bank.ids})
        self.assertEqual(wizard._get_payments(), issued | stale | void)
        wizard.status = 'stale'
        self.assertEqual(wizard._get_payments(), stale)
        wizard.status = 'all'
        action = wizard.action_print()
        self.assertEqual(action['report_name'], 'om_l10n_in_check_printing.report_cheque_register')
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_l10n_in_check_printing.report_cheque_register', wizard.ids)[0].decode()
        self.assertIn(stale.check_number, html)
        self.assertIn('Cheque Register', html)
        self.assertIn('2,000.00', html)  # the void cheque is left out of the total

    def test_positive_pay_rows(self):
        small = self._pay(49999.99)
        large = self._pay(50000)
        larger = self._pay(120000)
        void = self._pay(90000)
        (small | large | larger | void).write({'is_sent': True})
        void.action_void_check()
        not_printed = self._pay(80000)
        wizard = self.env['om.l10n.in.positive.pay'].create({
            'journal_id': self.bank.id, 'date_from': date(2026, 12, 1), 'date_to': date(2026, 12, 31),
            'file_format': 'csv',
        })
        self.assertEqual(wizard._get_payments(), large | larger)
        self.assertFalse((small | void | not_printed) & wizard._get_payments())
        wizard.action_export()
        rows = list(csv.reader(io.StringIO(wizard.data_file.content.decode())))
        self.assertEqual(rows, [
            ['Account Number', 'Cheque Number', 'Cheque Date', 'Amount', 'Payee Name'],
            ['30001234567', large.check_number, '05/12/2026', '50000.00', 'Malabar Traders'],
            ['30001234567', larger.check_number, '05/12/2026', '120000.00', 'Malabar Traders'],
        ])
        self.assertEqual(wizard.payment_count, 2)
        self.assertTrue(large.om_in_positive_pay_date)
        # sent once: the next file leaves them out, unless asked
        again = wizard.copy({'data_file': False})
        with self.assertRaises(UserError):
            again.action_export()
        again.write({'only_new': False, 'file_format': 'xlsx'})
        again.action_export()
        self.assertTrue(again.data_file.content.startswith(b'PK'))
