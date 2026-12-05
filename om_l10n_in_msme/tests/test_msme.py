import io
from datetime import date

import openpyxl
from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon
from odoo.addons.om_l10n_in_msme.models import msme_rules


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestMsme(L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.default_company
        cls.env['om.l10n.in.msme.bank.rate'].search([]).unlink()
        cls.env['om.l10n.in.msme.bank.rate'].create({'date_from': '2020-01-01', 'bank_rate': 6.5})  # 19.5 %
        cls.micro = cls.msme_vendor('Micro Works', 'AAACM1234K', 'micro', 'manufacturing', 'UDYAM-KL-07-0012345')
        cls.small = cls.msme_vendor('Small Services', 'AAACS2345L', 'small', 'services', 'UDYAM-KL-08-0023456')
        cls.trader = cls.msme_vendor('Trade House', 'AAACT3456M', 'micro', 'trading', 'UDYAM-TN-01-0034567')
        cls.medium = cls.msme_vendor('Medium Mills', 'AAACD4567N', 'medium', 'manufacturing', 'UDYAM-MH-02-0045678')
        cls.bank_journal = cls.company_data['default_journal_bank']

    @classmethod
    def msme_vendor(cls, name, pan, msme_type, activity, number):
        entity = cls.env['l10n_in.pan.entity'].create({
            'name': pan, 'msme_type': msme_type, 'msme_number': number, 'om_msme_activity': activity,
            'om_msme_registration_date': '2021-01-01'})
        return cls.env['res.partner'].create({
            'name': name, 'is_company': True, 'l10n_in_pan_entity_id': entity.id,
            'country_id': cls.env.ref('base.in').id})

    def bill(self, partner, bill_date, amount=100000.0, post=True, **values):
        move = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': partner.id, 'invoice_date': bill_date, 'date': bill_date,
            'company_id': self.company.id,
            'invoice_line_ids': [Command.create({
                'name': 'Goods', 'quantity': 1, 'price_unit': amount, 'tax_ids': [Command.clear()],
                'account_id': self.company_data['default_account_expense'].id})],
            **values,
        })
        if post:
            move.action_post()
        return move

    def pay(self, bills, pay_date, amount=None):
        values = {'payment_date': pay_date, 'journal_id': self.bank_journal.id}
        if amount is not None:
            values['amount'] = amount
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bills.ids).create(values)
        return wizard._create_payments()

    # ------------------------------------------------------------------
    # Vendor data and due dates
    # ------------------------------------------------------------------

    def test_udyam_number_check(self):
        entity = self.micro.l10n_in_pan_entity_id
        entity.msme_number = ' udyam-kl-07-0099999 '
        self.assertEqual(entity.msme_number, 'UDYAM-KL-07-0099999')
        for wrong in ('UDYAM-KL-7-0012345', 'UDYAM-K1-07-0012345', 'UDYAM-KL-07-001234', 'UAM-KL-07-0012345'):
            with self.assertRaises(ValidationError):
                entity.msme_number = wrong
        with self.assertRaises(ValidationError):
            self.micro.om_msme_agreed_days = 46

    def test_due_dates(self):
        start = date(2026, 1, 10)
        self.assertEqual(msme_rules.due_date(start), date(2026, 1, 25))          # no agreement: 15 days
        self.assertEqual(msme_rules.due_date(start, 30), date(2026, 2, 9))      # agreed 30 days
        self.assertEqual(msme_rules.due_date(start, 90), date(2026, 2, 24))     # agreement capped at 45 days
        plain = self.bill(self.micro, '2026-01-10')
        self.assertTrue(plain.om_msme_covered)
        self.assertEqual(plain.om_msme_due_date, date(2026, 1, 25))
        self.micro.om_msme_agreed_days = 45
        agreed = self.bill(self.micro, '2026-01-10', om_msme_acceptance_date='2026-01-20')
        self.assertEqual(agreed.om_msme_agreed_days, 45)
        self.assertEqual(agreed.om_msme_start_date, date(2026, 1, 20))           # acceptance overrides bill date
        self.assertEqual(agreed.om_msme_due_date, date(2026, 3, 6))
        agreed.om_msme_agreed_days = 60
        self.assertEqual(agreed.om_msme_due_date, date(2026, 3, 6))

    def test_coverage(self):
        self.assertTrue(self.bill(self.small, '2026-01-10').om_msme_covered)
        trader_bill = self.bill(self.trader, '2026-01-10')
        medium_bill = self.bill(self.medium, '2026-01-10')
        for move in trader_bill | medium_bill:
            self.assertTrue(move.om_msme_applicable)
            self.assertFalse(move.om_msme_covered)
        self.micro.l10n_in_pan_entity_id.om_msme_valid_from = '2026-02-01'
        early = self.bill(self.micro, '2026-01-31')
        self.assertFalse(early.om_msme_applicable)
        self.assertFalse(early.om_msme_due_date)
        self.assertTrue(self.bill(self.micro, '2026-02-01').om_msme_covered)

    def test_overdue_and_payment_status(self):
        bill = self.bill(self.micro, '2026-01-10')                              # due 25 January
        with freeze_time('2026-01-20'):
            bill.invalidate_recordset(['om_msme_alert', 'om_msme_days_left'])
            self.assertEqual(bill.om_msme_alert, 'near')
            self.assertEqual(bill.om_msme_days_left, 5)
        with freeze_time('2026-02-04'):
            bill.invalidate_recordset(['om_msme_alert', 'om_msme_days_overdue'])
            self.assertEqual(bill.om_msme_alert, 'overdue')
            self.assertEqual(bill.om_msme_days_overdue, 10)
            wizard = self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=bill.ids).create({'payment_date': '2026-02-04'})
            self.assertIn('10 days after the MSME limit', wizard.om_msme_warning)
        self.assertEqual(bill.om_msme_payment_status, 'open')
        self.pay(bill, '2026-02-04')
        self.assertEqual(bill.om_msme_paid_date, date(2026, 2, 4))
        self.assertEqual(bill.om_msme_payment_status, 'paid_late')
        self.assertEqual(bill.om_msme_days_overdue, 10)
        self.assertFalse(bill.om_msme_alert)
        on_time = self.bill(self.small, '2026-01-10')
        self.pay(on_time, '2026-01-25')                                          # last day of the limit
        self.assertEqual(on_time.om_msme_payment_status, 'paid_on_time')

    # ------------------------------------------------------------------
    # Section 43B(h)
    # ------------------------------------------------------------------

    @freeze_time('2026-12-05')
    def test_43bh_year_end(self):
        in_time = self.bill(self.micro, '2026-03-20')                        # due 4 April 2026
        self.pay(in_time, '2026-04-02')
        late = self.bill(self.small, '2026-03-20')                           # paid before the return date, late
        self.pay(late, '2026-05-15')
        partly = self.bill(self.micro, '2026-03-25', 50000.0)                # due 9 April
        self.pay(partly, '2026-04-09', 20000.0)
        self.pay(partly, '2026-06-30')
        in_year = self.bill(self.micro, '2026-01-05')                        # paid late but within the year
        self.pay(in_year, '2026-03-10')
        unpaid = self.bill(self.small, '2026-02-01', 30000.0)
        trader = self.bill(self.trader, '2026-03-20')
        report = self.env['om.l10n.in.msme.disallowance'].create({
            'company_id': self.company.id, 'year': 2026, 'show_excluded': True})
        report.action_compute()
        lines = {line.move_id: line for line in report.line_ids}
        self.assertNotIn(in_year, lines)
        self.assertEqual((lines[in_time].status, lines[in_time].disallowed), ('allowed', 0.0))
        self.assertEqual((lines[late].status, lines[late].disallowed), ('disallowed', 100000.0))
        self.assertEqual((lines[partly].status, lines[partly].paid_in_time, lines[partly].disallowed),
                         ('partly', 20000.0, 30000.0))
        self.assertEqual((lines[unpaid].status, lines[unpaid].disallowed), ('disallowed', 30000.0))
        self.assertEqual(lines[trader].status, 'excluded')
        self.assertEqual(report.amount_disallowed, 160000.0)
        # The next year deducts what was disallowed and paid in it.
        following = self.env['om.l10n.in.msme.disallowance'].create({'company_id': self.company.id, 'year': 2027})
        following.action_compute()
        allowed = {line.move_id: line.allowed_now for line in following.line_ids}
        self.assertEqual(allowed, {late: 100000.0, partly: 30000.0})

    def test_43bh_not_due_yet(self):
        bill = self.bill(self.micro, '2026-03-25')
        with freeze_time('2026-04-01'):
            report = self.env['om.l10n.in.msme.disallowance'].create({'company_id': self.company.id, 'year': 2026})
            report.action_compute()
        self.assertEqual((report.line_ids.status, report.line_ids.pending), ('pending', 100000.0))
        self.assertEqual(bill, report.line_ids.move_id)

    # ------------------------------------------------------------------
    # Interest of section 16
    # ------------------------------------------------------------------

    def test_interest_compounding(self):
        def rate(day):
            return 19.5
        due = date(2025, 5, 15)
        # Two full monthly rests (16 May - 15 June, 16 June - 15 July): compounded once.
        two_months = msme_rules.interest(100000.0, [], due, date(2025, 7, 15), rate)
        self.assertAlmostEqual(two_months, 100000.0 * ((1 + 0.195 / 12) ** 2 - 1), places=6)
        # Half a rest more: the third month counts its days on the compounded base.
        base = 100000.0 * (1 + 0.195 / 12) ** 2
        part = msme_rules.interest(100000.0, [], due, date(2025, 7, 31), rate)
        self.assertAlmostEqual(part, base - 100000.0 + base * 0.195 / 12 * 16 / 31, places=6)
        # Paid on the due date: no interest; paid the day after: one day.
        self.assertEqual(msme_rules.interest(100000.0, [(due, 100000.0)], due, date(2025, 8, 1), rate), 0.0)
        one_day = msme_rules.interest(100000.0, [(date(2025, 5, 16), 100000.0)], due, date(2025, 8, 1), rate)
        self.assertAlmostEqual(one_day, 100000.0 * 0.195 / 12 / 31, places=6)
        # Half paid on the last day of the first month: the second month runs on the rest plus the first
        # month's interest.
        half = msme_rules.interest(100000.0, [(date(2025, 6, 15), 50000.0)], due, date(2025, 7, 15), rate)
        first = 100000.0 * 0.195 / 12
        self.assertAlmostEqual(half, first + (50000.0 + first) * 0.195 / 12, places=6)

        def stepped(day):
            return 19.5 if day < date(2025, 6, 16) else 18.0
        self.assertAlmostEqual(
            msme_rules.interest(100000.0, [], due, date(2025, 7, 15), stepped),
            first + (100000.0 + first) * 0.18 / 12, places=6)

    def test_interest_report_and_entry(self):
        bill = self.bill(self.micro, '2025-05-01', om_msme_acceptance_date='2025-04-30')  # due 15 May 2025
        self.pay(bill, '2025-07-15')
        self.bill(self.medium, '2025-05-01')                                  # no interest for medium
        expected = round(100000.0 * ((1 + 0.195 / 12) ** 2 - 1), 2)
        self.assertEqual(bill._om_msme_interest(date(2025, 9, 30)), expected)
        self.company.om_msme_interest_account_id = self.company_data['default_account_expense']
        report = self.env['om.l10n.in.msme.interest'].create({'company_id': self.company.id,
                                                             'date_to': '2025-09-30'})
        report.action_compute()
        self.assertEqual(report.line_ids.move_id, bill)
        self.assertEqual(report.line_ids.days_late, 61)
        self.assertEqual(report.amount_interest, expected)
        report.action_create_entry()
        move = report.move_ids
        payable = move.line_ids.filtered('om_msme_interest_bill_id')
        self.assertEqual((payable.om_msme_interest_bill_id, payable.credit, payable.partner_id),
                         (bill, expected, self.micro))
        self.assertEqual(report.amount_to_book, 0.0)
        move.action_post()
        figures = self.company._om_msme_schedule3_dues(date(2026, 3, 31))
        self.assertEqual(figures['interest_booked'], expected)
        self.assertEqual(figures['principal_paid_late'], 100000.0)
        self.assertEqual(figures['interest_on_paid_late'], expected)
        self.assertEqual(figures['principal_unpaid'], 0.0)

    def test_schedule3_dues(self):
        self.bill(self.micro, '2026-03-01', 40000.0)
        self.bill(self.small, '2026-03-10', 25000.0)
        self.bill(self.medium, '2026-03-10', 99000.0)
        self.bill(self.trader, '2026-03-10', 11000.0)
        paid = self.bill(self.micro, '2026-03-05', 5000.0)
        self.pay(paid, '2026-03-06')
        figures = self.company._om_msme_schedule3_dues(date(2026, 3, 31))
        # Read as the Schedule III trade payables: every micro or small vendor, traders included.
        self.assertEqual(figures['principal_unpaid'], 76000.0)
        self.assertEqual(figures['partner_principal'],
                         {self.micro.id: 40000.0, self.small.id: 25000.0, self.trader.id: 11000.0})
        self.assertEqual(figures['principal_unpaid_covered'], 65000.0)
        # Same figure as the Schedule III Balance Sheet of om_l10n_in_reports.
        self.env.user.group_ids |= self.env.ref('account.group_account_readonly')
        balance_sheet = self.env['om.l10n.in.balance.sheet'].om_get_report(
            {'date_preset': 'custom', 'date_from': '2025-04-01', 'date_to': '2026-03-31'})
        msme_lines = [line['values']['n'] for line in balance_sheet['lines']
                      if line['id'] in ('l-tp_msme', 'l-nc_tp_msme')]
        self.assertAlmostEqual(sum(msme_lines), figures['principal_unpaid'])
        self.assertGreater(figures['interest_unpaid'], 0.0)                   # micro bill late since 16 March

    # ------------------------------------------------------------------
    # MSME Form 1
    # ------------------------------------------------------------------

    def test_form1_rows(self):
        old = self.bill(self.micro, '2026-01-10')                             # 80 days at 31 March
        self.pay(old, '2026-02-01', 30000.0)
        self.bill(self.small, '2026-03-01')                                   # 30 days: not reported
        settled = self.bill(self.small, '2025-12-01')
        self.pay(settled, '2026-03-30')                                       # paid before the period end
        self.bill(self.medium, '2025-12-01')                                  # medium: not reported
        later = self.bill(self.micro, '2026-04-02')                           # after the period
        form = self.env['om.l10n.in.msme.form1'].create({'company_id': self.company.id, 'year': 2026, 'half': 'h2'})
        self.assertEqual((form.date_start, form.date_end), (date(2025, 10, 1), date(2026, 3, 31)))
        form.action_compute()
        self.assertEqual(form.line_ids.move_id, old)
        line = form.line_ids
        self.assertEqual((line.amount_due, line.due_date, line.days_outstanding, line.udyam_number, line.pan),
                         (70000.0, date(2026, 1, 25), 80, 'UDYAM-KL-07-0012345', 'AAACM1234K'))
        line.reason = 'Quality dispute'
        form.action_compute()
        self.assertEqual(form.line_ids.reason, 'Quality dispute')
        self.assertEqual(old.om_msme_delay_reason, 'Quality dispute')
        form.action_export_xlsx()
        sheet = openpyxl.load_workbook(io.BytesIO(form.xlsx_file.content)).active
        self.assertEqual(sheet.cell(4, 1).value, 'Micro Works')
        self.assertEqual(sheet.cell(4, 8).value, 70000.0)
        self.assertEqual(sheet.cell(4, 10).value, 'Quality dispute')
        self.assertNotIn(later, form.line_ids.move_id)
