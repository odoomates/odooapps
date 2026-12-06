import csv
import io
from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_uk_cis.models.cis_return import tax_month


@tagged('post_install', '-at_install')
class TestCis(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('gb')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({'om_cis_contractor': True, 'om_cis_employer_ref': '123/AB456'})
        cls.labour = cls.env['product.product'].create({'name': 'Bricklaying', 'om_cis_labour': True,
                                                        'supplier_taxes_id': [Command.clear()]})
        cls.bricks = cls.env['product.product'].create({'name': 'Bricks', 'supplier_taxes_id': [Command.clear()]})
        cls.builder = cls.env['res.partner'].create({
            'name': 'Dan Fixer Ltd', 'email': 'dan@example.com', 'is_company': True,
            'om_cis_status': 'net', 'om_cis_verification_number': 'V1234567890',
            'additional_identifiers': {'GB_UTR': '1234567890'},
        })
        cls.cis_20 = cls.env['account.chart.template'].ref('om_cis_purchase_20')

    def _paid_bill(self, partner, day, labour=1000.0, materials=500.0):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': partner.id, 'invoice_date': day,
            'invoice_line_ids': [Command.create({'product_id': self.labour.id, 'price_unit': labour}),
                                 Command.create({'product_id': self.bricks.id, 'price_unit': materials})],
        })
        bill.action_post()
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create(
            {'payment_date': day})._create_payments()
        return bill

    def _return(self, day):
        date_from, date_to = tax_month(day)
        cis_return = self.env['om.l10n.uk.cis.return'].create({'date_from': date_from, 'date_to': date_to})
        cis_return.action_compute()
        return cis_return

    def test_tax_month(self):
        self.assertEqual(tax_month(date(2026, 4, 5)), (date(2026, 3, 6), date(2026, 4, 5)))
        self.assertEqual(tax_month(date(2026, 4, 6)), (date(2026, 4, 6), date(2026, 5, 5)))
        cis_return = self.env['om.l10n.uk.cis.return'].create({'date_from': date(2026, 4, 6),
                                                                'date_to': date(2026, 5, 5)})
        self.assertEqual(cis_return.due_date, date(2026, 5, 19))
        with self.assertRaises(UserError):
            cis_return.date_to = date(2026, 5, 31)

    def test_cis_tax_on_labour(self):
        """ The labour of a net subcontractor gets the CIS 20% deduction; materials and the labour of others do
        not. """
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.builder.id, 'invoice_date': date(2026, 4, 10),
            'invoice_line_ids': [Command.create({'product_id': self.labour.id, 'price_unit': 100}),
                                 Command.create({'product_id': self.bricks.id, 'price_unit': 50})],
        })
        self.assertEqual(bill.invoice_line_ids[0].tax_ids & self.company._om_cis_taxes(), self.cis_20)
        self.assertFalse(bill.invoice_line_ids[1].tax_ids & self.company._om_cis_taxes())
        other = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.partner_a.id, 'invoice_date': date(2026, 4, 10),
            'invoice_line_ids': [Command.create({'product_id': self.labour.id, 'price_unit': 100})],
        })
        self.assertFalse(other.invoice_line_ids.tax_ids & self.company._om_cis_taxes())

    def test_return_figures(self):
        """ The payment of the bill: labour and materials apart, 20% withheld on the labour, the CIS300 file in
        whole pounds for payments and materials. """
        self._paid_bill(self.builder, date(2026, 4, 10), labour=1000.4, materials=500.0)
        cis_return = self._return(date(2026, 4, 10))
        line = cis_return.line_ids
        self.assertEqual(line.partner_id, self.builder)
        self.assertAlmostEqual(line.labour, 1000.4)
        self.assertAlmostEqual(line.materials, 500.0)
        self.assertAlmostEqual(line.deduction, 200.08)
        self.assertAlmostEqual(line.gross, 1500.4)
        self.assertFalse(cis_return.nil_return)
        rows = cis_return._file_rows()
        self.assertEqual(rows[1][1], '1234567890')
        self.assertEqual(rows[1][6:], [1500, 500, '200.08'])
        action = cis_return.action_export_csv()
        attachment = self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        self.assertEqual(list(csv.reader(io.StringIO(attachment.raw.decode())))[1][8], '200.08')
        self.assertIn('No problem found', cis_return.check_message)
        # a payment of another tax month is not on the return
        self.assertFalse(self._return(date(2026, 5, 10)).line_ids)

    def test_checks_and_filing(self):
        self.builder.additional_identifiers = {}
        self._paid_bill(self.builder, date(2026, 4, 10))
        cis_return = self._return(date(2026, 4, 10))
        self.assertTrue(cis_return.check_errors)
        self.assertIn('has no UTR', cis_return.check_message)
        with self.assertRaisesRegex(UserError, 'errors'):
            cis_return.action_file()
        self.builder.additional_identifiers = {'GB_UTR': '1234567890'}
        with self.assertRaisesRegex(UserError, 'declarations'):
            cis_return.action_file()
        cis_return.write({'declaration_employment': True, 'declaration_verification': True})
        cis_return.action_file()
        self.assertEqual(cis_return.state, 'filed')
        with self.assertRaises(UserError):
            cis_return.action_compute()

    def test_wrong_deduction_and_nil_return(self):
        """ A deduction that is not the rate of the status is a warning; a month without payment is a nil return
        filed without declarations. """
        self.builder.om_cis_status = 'unmatched'
        self.builder.om_cis_verification_number = 'V1234567890/A'
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.builder.id, 'invoice_date': date(2026, 4, 10),
            'invoice_line_ids': [Command.create({'product_id': self.labour.id, 'price_unit': 1000,
                                                 'tax_ids': [Command.set(self.cis_20.ids)]})],
        })
        bill.action_post()
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create(
            {'payment_date': date(2026, 4, 10)})._create_payments()
        cis_return = self._return(date(2026, 4, 10))
        self.assertIn('300.00 expected', cis_return.check_message)
        self.assertFalse(cis_return.check_errors)
        nil = self._return(date(2026, 6, 10))
        self.assertTrue(nil.nil_return)
        nil.action_file()
        self.assertEqual(nil.state, 'filed')

    def test_verification_number(self):
        with self.assertRaises(ValidationError):
            self.builder.om_cis_verification_number = '1234567890'
