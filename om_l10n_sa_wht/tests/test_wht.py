from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_sa_wht.tests.common import sa_wht_books


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestSaWht(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('sa')
    def setUpClass(cls):
        super().setUpClass()
        cls.books = sa_wht_books(cls.env, cls.company_data['company'])
        cls.company = cls.books['company']
        cls.november = cls.env['om.l10n.sa.wht.return'].create({
            'company_id': cls.company.id, 'date_from': '2026-11-01'})
        cls.november.action_compute()

    def lines(self, record=None):
        return {(line.partner_id.name, line.category): (line.base_amount, line.tax_amount)
                for line in (record or self.november).line_ids}

    def test_monthly_return(self):
        # month of the payment: the rent billed in October and paid in November is in November
        self.assertEqual(self.lines(), {
            ('Dubai Properties FZE', '1'): (10000.0, 526.32),  # grossed up: borne by the payer
            ('Munich Brands GmbH', '6'): (20000.0, 3000.0),
            ('London Engineering Ltd', '3'): (4000.0, 100.0),  # treaty rate 2.5 %
            ('Jeddah Advisory', '8'): (1000.0, 200.0),
        })
        self.assertEqual(self.november.tax_total, 3826.32)
        self.assertEqual(self.november.date_due, fields.Date.to_date('2026-12-10'))
        # nothing paid in October
        october = self.env['om.l10n.sa.wht.return'].create({'company_id': self.company.id,
                                                            'date_from': '2026-10-01'})
        october.action_compute()
        self.assertFalse(october.line_ids)

    def test_treaty_rate_needs_a_valid_certificate(self):
        consultant = self.books['partners']['consultant']
        consultant.om_sa_wht_certificate_date_to = '2026-10-31'
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': consultant.id, 'invoice_date': '2026-11-20',
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 1000.0,
                                                 'tax_ids': [Command.set(self.books['taxes']['technical'].ids)]})]})
        bill.action_post()
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({
                'payment_date': '2026-11-21', 'journal_id': self.books['bank'].id})
        payment = wizard._create_payments()
        withheld = payment.move_id.line_ids.filtered(lambda line: line.account_id.code == '210810')
        self.assertEqual(withheld.balance, -50.0)

    def test_checks(self):
        found = {(check.check, check.partner_id.name, check.move_id) for check in self.november.check_ids}
        self.assertIn(('resident', 'Jeddah Advisory', self.env['account.move']), found)
        self.assertIn(('tin', 'Dubai Properties FZE', self.env['account.move']), found)
        self.assertIn(('unpaid', 'Dubai Properties FZE', self.books['bills']['unpaid']), found)
        self.assertFalse([check for check in found if check[1] in ('Munich Brands GmbH', 'London Engineering Ltd')])

    def test_edited_line_is_kept(self):
        line = self.november.line_ids.filtered(lambda line: line.category == '6')
        line.write({'tax_amount': 2900.0, 'note': 'Corrected'})
        self.assertTrue(line.is_manual)
        self.november.action_compute()
        self.assertEqual(line.tax_amount, 2900.0)
        self.assertEqual(line.computed_tax, 3000.0)
        line.action_reset_to_books()
        self.assertEqual(line.tax_amount, 3000.0)

    def test_filed_return_is_locked(self):
        with self.assertRaises(UserError):
            self.november.action_file()
        self.november.write({'zatca_reference': 'WHT-NOV', 'filing_date': '2026-12-08'})
        self.november.action_file()
        with self.assertRaises(UserError):
            self.november.line_ids[0].write({'tax_amount': 1.0})
        with self.assertRaises(UserError):
            self.november.action_compute()
        with self.assertRaises(UserError):
            self.november.unlink()
        self.november.action_draft()
        self.november.line_ids[0].write({'note': 'ok'})

    def test_late_payment_fine(self):
        payable = self.env['account.account'].search([
            ('company_ids', 'in', self.company.id), ('code', '=', '210810')])
        bank = self.books['bank']
        move = self.env['account.move'].create({
            'journal_id': bank.id, 'date': '2027-01-15',
            'line_ids': [
                Command.create({'account_id': payable.id, 'debit': 3826.32}),
                Command.create({'account_id': bank.default_account_id.id, 'credit': 3826.32}),
            ]})
        move.action_post()
        self.november.payment_move_id = move
        # 36 days late: two started periods of 30 days, 1 % each
        self.assertEqual(self.november.days_late, 36)
        self.assertEqual(self.november.paid_amount, 3000.0 + 100.0 + 200.0 + 526.32)
        self.assertEqual(self.november.fine_estimate, 76.53)

    def test_certificates(self):
        self.november.action_create_certificates()
        certificates = self.november.certificate_ids
        self.assertEqual(len(certificates), 4)
        munich = certificates.filtered(lambda cert: cert.partner_id.name == 'Munich Brands GmbH')
        self.assertEqual((munich.base_total, munich.tax_total), (20000.0, 3000.0))
        self.assertNotEqual(munich.name, '/')
        # created once
        self.november.action_create_certificates()
        self.assertEqual(len(self.november.certificate_ids), 4)
        pdf, _type = self.env['ir.actions.report']._render_qweb_html(
            'om_l10n_sa_wht.action_report_wht_certificate', munich.ids)
        self.assertIn(b'Munich Brands GmbH', pdf)

    def test_annual_statement(self):
        self.november.write({'zatca_reference': 'WHT-NOV', 'filing_date': '2026-12-08'})
        self.november.action_file()
        annual = self.env['om.l10n.sa.wht.annual'].create({'company_id': self.company.id, 'year': 2026})
        annual.action_compute()
        self.assertEqual(annual.tax_total, 3826.32)
        self.assertEqual(annual.monthly_tax_total, 3826.32)
        self.assertFalse(annual.missing_months)
        self.assertEqual(annual.date_due, fields.Date.to_date('2027-04-30'))
        self.november.action_draft()
        annual.invalidate_recordset(['missing_months'])
        self.assertEqual(annual.missing_months, 'Nov')
