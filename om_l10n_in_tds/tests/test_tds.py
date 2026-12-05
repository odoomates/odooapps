from odoo import Command
from odoo.tests import Form, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestOmL10nInTds(L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.default_company
        cls.company.write({'state_id': cls.env.ref('base.state_in_kl').id, 'l10n_in_tan': 'TVDA12345B'})
        ChartTemplate = cls.env['account.chart.template']
        cls.tds_contract = ChartTemplate.ref('tds_1_us_393_1_6_i_a')  # 1 %, 30 000 / 100 000
        cls.tds_contract_sale = ChartTemplate.ref('tds_sale_1_us_393_1_6_i_a')
        cls.tds_contract_sale.active = True
        cls.pan = cls.env['l10n_in.pan.entity'].create({'name': 'ZXCPT4321K'})
        cls.contractor = cls.env['res.partner'].create({
            'name': 'Contractor', 'country_id': cls.country_in.id, 'l10n_in_pan_entity_id': cls.pan.id,
        })
        cls.no_pan_vendor = cls.env['res.partner'].create({'name': 'No PAN Vendor', 'country_id': cls.country_in.id})
        cls.expense_account = cls.company_data['default_account_expense']

    def _bill(self, partner, amount, day, post=True, apply=True):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': partner.id, 'invoice_date': day, 'date': day,
            'invoice_line_ids': [Command.create({
                'name': 'Work', 'price_unit': amount, 'account_id': self.expense_account.id,
                'tax_ids': [Command.set(self.tds_contract.ids)],
            })],
        })
        if apply:
            bill.action_om_tds_apply_rules()
        if post:
            bill.action_post()
        return bill

    def _withhold(self, move, day):
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({'payment_date': day})
        if move.move_type == 'out_invoice':
            with Form(wizard) as form:
                form.withhold = 'withhold_pay'
                with form.withholding_line_ids.new() as line:
                    line.tax_id = self.tds_contract_sale
                    line.base_amount = abs(move.amount_untaxed)
        return wizard._create_payments()

    def test_thresholds_and_catch_up(self):
        first = self._bill(self.contractor, 20000.0, '2026-05-01')
        second = self._bill(self.contractor, 25000.0, '2026-06-01')
        self.assertEqual(first.withholding_total_amount_currency, 0.0)
        self.assertEqual(second.withholding_total_amount_currency, 0.0)
        self.assertEqual(second.invoice_line_ids.om_tds_reason, 'Y')
        # The yearly limit of 100 000 is crossed: TDS on this bill and on the 45 000 left without TDS.
        third = self._bill(self.contractor, 70000.0, '2026-07-01')
        self.assertEqual(third.invoice_line_ids.om_tds_extra_base, 45000.0)
        self.assertEqual(third.withholding_total_amount_currency, 1150.0)
        payment = self._withhold(third, '2026-07-05')
        tax_line = payment.move_id.line_ids.filtered('tax_line_id')
        self.assertEqual(tax_line.balance, -1150.0)
        self.assertEqual(tax_line.tax_base_amount, -115000.0)
        # A single amount above 30 000 is taxed even below the yearly limit (next financial year).
        single = self._bill(self.contractor, 31000.0, '2027-04-10')
        self.assertEqual(single.withholding_total_amount_currency, 310.0)

    def test_rules_on_posting(self):
        self.company.om_tds_rules_mode = 'auto'
        bill = self._bill(self.contractor, 20000.0, '2026-05-01', apply=False)
        self.assertEqual(bill.withholding_total_amount_currency, 0.0)
        self.company.om_tds_rules_mode = 'warn'
        bill = self._bill(self.contractor, 5000.0, '2026-05-02', post=False, apply=False)
        self.assertEqual(bill.withholding_total_amount_currency, 50.0)
        self.assertTrue(bill.om_tds_check_needed)

    def test_lower_deduction_certificate_limit(self):
        certificate = self.env['om.l10n.in.tds.certificate'].create({
            'name': 'LDC0001', 'pan_entity_id': self.pan.id,
            'section_id': self.tds_contract.om_tds_section_id.id, 'certificate_type': 'lower', 'rate': 0.5,
            'date_from': '2026-04-01', 'date_to': '2027-03-31', 'amount_limit': 60000.0,
        })
        first = self._bill(self.contractor, 40000.0, '2026-05-01')
        self.assertEqual(first.withholding_total_amount_currency, 200.0)
        self.assertEqual(first.invoice_line_ids.om_tds_reason, 'A')
        # 20 000 left on the certificate at 0.5 %, the other 20 000 at the normal 1 %.
        second = self._bill(self.contractor, 40000.0, '2026-06-01')
        self.assertEqual(second.withholding_total_amount_currency, 300.0)
        self.assertEqual(certificate.consumed_amount, 60000.0)
        self.assertEqual(certificate.remaining_amount, 0.0)
        # Outside its validity the certificate does not apply.
        late = self._bill(self.contractor, 40000.0, '2027-04-05')
        self.assertEqual(late.withholding_total_amount_currency, 400.0)

    def test_pan_missing_or_inoperative(self):
        bill = self._bill(self.no_pan_vendor, 50000.0, '2026-05-01')
        self.assertEqual(bill.withholding_total_amount_currency, 10000.0)
        self.assertEqual(bill.invoice_line_ids.om_tds_reason, 'C')
        self.pan.om_pan_status = 'inoperative'
        bill = self._bill(self.contractor, 50000.0, '2026-05-02')
        self.assertEqual(bill.withholding_total_amount_currency, 10000.0)

    def test_challan_allocation(self):
        payments = self._withhold(self._bill(self.contractor, 40000.0, '2026-05-01'), '2026-05-03') \
            | self._withhold(self._bill(self.contractor, 50000.0, '2026-05-10'), '2026-05-12')
        challan = self.env['om.l10n.in.tds.challan'].create({
            'bsr_code': '0510002', 'date': '2026-06-05', 'serial': '12345', 'tax_amount': 500.0,
            'interest_amount': 10.0,
        })
        self.company.om_tds_interest_account_id = self.expense_account
        challan.action_allocate()
        self.assertEqual(challan.line_ids, payments.move_id.line_ids.filtered('tax_line_id')[:1])
        self.assertEqual(challan.allocated_amount, 400.0)
        self.assertEqual(challan.unallocated_amount, 100.0)
        challan.tax_amount = 900.0
        challan.action_allocate()
        self.assertEqual(challan.allocated_amount, 900.0)
        self.assertEqual(challan.unallocated_amount, 0.0)
        challan.action_create_payment_entry()
        self.assertEqual(challan.move_id.state, 'draft')
        self.assertEqual(sum(challan.move_id.line_ids.filtered(lambda l: l.balance > 0).mapped('balance')), 910.0)

    def test_quarterly_rows_and_file(self):
        self._bill(self.contractor, 20000.0, '2026-05-01')
        self._bill(self.contractor, 25000.0, '2026-06-01')
        payment = self._withhold(self._bill(self.contractor, 70000.0, '2026-07-01'), '2026-07-05')
        challan = self.env['om.l10n.in.tds.challan'].create({
            'bsr_code': '0510002', 'date': '2026-08-05', 'serial': '00042', 'tax_amount': 1150.0,
        })
        challan.action_allocate()
        Return = self.env['om.l10n.in.tds.return']
        q1 = Return.create({'form_type': '26Q', 'year_start': 2026, 'quarter': 'Q1'})
        q1.action_compute()
        self.assertEqual(q1.form_number, '140')
        self.assertRecordValues(q1.line_ids, [
            {'amount_paid': 20000.0, 'tax_amount': 0.0, 'reason': 'Y', 'section_code': '1023', 'challan_id': False},
            {'amount_paid': 25000.0, 'tax_amount': 0.0, 'reason': 'Y', 'section_code': '1023', 'challan_id': False},
        ])
        q2 = Return.create({'form_type': '26Q', 'year_start': 2026, 'quarter': 'Q2'})
        q2.action_compute()
        self.assertRecordValues(q2.line_ids, [{
            'move_line_id': payment.move_id.line_ids.filtered('tax_line_id').id, 'pan': 'ZXCPT4321K',
            'amount_paid': 115000.0, 'tax_amount': 1150.0, 'rate': 1.0, 'section_code': '1023',
            'challan_id': challan.id,
        }])
        q2.action_export_file()
        text = q2.file_data.content.decode()
        records = [line for line in text.split('\r\n') if line]
        self.assertEqual([r.split('^')[1] for r in records], ['FH', 'BH', 'CD', 'DD'])
        self.assertEqual([r.count('^') for r in records], [17, 71, 29, 44])
        dd = records[3].split('^')
        self.assertEqual((dd[7], dd[14], dd[19], dd[23]), ('ZXCPT4321K', '1023', '115000.00', '1150.00'))
        # Up to the financial year 2025-26 the old layout applies.
        old = Return.create({'form_type': '26Q', 'year_start': 2025, 'quarter': 'Q4'})
        self.assertEqual(old.form_number, '26Q')

    def test_26as_match(self):
        customers = self.env['res.partner'].create([
            {'name': 'Customer One', 'country_id': self.country_in.id, 'l10n_in_tan': 'MUMC12345D'},
            {'name': 'Customer Two', 'country_id': self.country_in.id, 'l10n_in_tan': 'BLRC54321E'},
            {'name': 'Customer Three', 'country_id': self.country_in.id, 'l10n_in_tan': 'DELC11111F'},
        ])
        for customer, amount in zip(customers, (100000.0, 50000.0, 30000.0)):
            invoice = self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': customer.id, 'invoice_date': '2026-06-01',
                'invoice_line_ids': [Command.create({'name': 'Service', 'price_unit': amount, 'tax_ids': []})],
            })
            invoice.action_post()
            self._withhold(invoice, '2026-06-10')
        content = '\n'.join([
            'Name of Deductor,TAN of Deductor,Section,Transaction Date,Amount Paid / Credited,Tax Deducted',
            'Customer One,MUMC12345D,393(1),15-Jun-2026,100000.00,1000.00',
            'Customer Two,BLRC54321E,393(1),15-Jun-2026,50000.00,450.00',
            'Unknown Customer,HYDU99999G,393(1),15-Jun-2026,20000.00,200.00',
        ])
        statement = self.env['om.l10n.in.tds.26as'].create({
            'year_start': 2026, 'file_data': BinaryBytes(content.encode(), '26as.csv'), 'file_name': '26as.csv',
        })
        statement.action_import()
        status = {match.tan: (match.status, match.books_amount, match.statement_amount)
                  for match in statement.match_ids}
        self.assertEqual(status, {
            'MUMC12345D': ('matched', 1000.0, 1000.0),
            'BLRC54321E': ('difference', 500.0, 450.0),
            'DELC11111F': ('missing_statement', 300.0, 0.0),
            'HYDU99999G': ('missing_books', 0.0, 200.0),
        })
