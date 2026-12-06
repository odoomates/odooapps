import base64

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestPakistanWithholding(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pk')
    @AccountTestInvoicingCommon.setup_chart_template('pk')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.vat = '1234567-8'
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.section = cls.env.ref('om_l10n_pk_wht.section_goods_company')
        cls.tax_atl = cls.chart.ref('om_pk_wht_goods_company_atl')
        cls.tax_non_atl = cls.chart.ref('om_pk_wht_goods_company_non_atl')
        cls.vendor = cls.env['res.partner'].create({'name': 'Faisalabad Textiles (Pvt) Ltd', 'vat': '7654321-0',
                                                    'is_company': True})

    def bill(self, date, amount, partner=None):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.vendor).id,
            'invoice_date': fields.Date.to_date(date), 'date': fields.Date.to_date(date),
            'invoice_line_ids': [Command.create({'name': 'Yarn', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(self.tax_atl.ids)]})],
        })
        bill.action_post()
        return bill

    def pay(self, bill, date):
        register = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({'payment_date': fields.Date.to_date(date)})
        lines = register.withholding_line_ids
        payment = register._create_payments() if lines else None
        return lines, payment

    def test_sections_and_taxes(self):
        """Each section gets a tax at the ATL rate and an archived tax at the non-ATL rate, at the rates of the
        section, credited to Income tax Withholding Payable."""
        sections = self.env['om.l10n.pk.wht.section'].search([])
        self.assertGreaterEqual(len(sections), 19)
        payable = self.chart.ref('l10n_pk_2111600')
        for section in sections:
            taxes = self.env['account.tax'].with_context(active_test=False).search([
                ('company_id', '=', self.company.id), ('om_pk_wht_section_id', '=', section.id)])
            with self.subTest(section=section.display_name):
                atl = taxes.filtered(lambda tax: tax.om_pk_wht_kind == 'atl')
                non_atl = taxes.filtered(lambda tax: tax.om_pk_wht_kind == 'non_atl')
                self.assertEqual((atl.amount, atl.active), (-section.rate_atl, True))
                self.assertEqual((non_atl.amount, non_atl.active), (-section.rate_non_atl, False))
                self.assertTrue(all(taxes.mapped('is_withholding_tax')))
                self.assertEqual(taxes.invoice_repartition_line_ids.account_id, payable)
        self.assertEqual((self.section.payment_code, self.section.rate_atl, self.section.rate_non_atl),
                         ('64060058', 5.0, 10.0))

    def test_rate_from_the_atl_status(self):
        """The tax withheld from the payment follows the ATL status of the vendor."""
        bill = self.bill('2026-07-10', 100000.0)
        lines, _payment = self.pay(bill, '2026-07-20')
        self.assertEqual((lines.tax_id, lines.amount), (self.tax_atl, 5000.0))
        self.vendor.om_pk_atl_status = 'inactive'
        bill = self.bill('2026-07-11', 100000.0)
        lines, payment = self.pay(bill, '2026-07-20')
        self.assertEqual((lines.tax_id, lines.amount), (self.tax_non_atl, 10000.0))
        tax_line = payment.move_id.line_ids.filtered('tax_line_id')
        self.assertEqual((tax_line.tax_line_id, tax_line.balance), (self.tax_non_atl, -10000.0))

    def test_exemption_certificate(self):
        """A full exemption withholds nothing while valid; a reduced rate certificate withholds its tax."""
        reduced = self.chart.ref('om_pk_wht_goods_rice_atl')
        exemption = self.env['om.l10n.pk.wht.exemption'].create({
            'name': 'EXM-1', 'partner_id': self.vendor.id, 'section_id': self.section.id,
            'date_from': fields.Date.to_date('2026-07-01'), 'date_to': fields.Date.to_date('2026-09-30'),
            'exemption_code': '001'})
        lines, _payment = self.pay(self.bill('2026-07-10', 100000.0), '2026-07-20')
        self.assertFalse(lines)
        # out of the validity of the certificate
        lines, _payment = self.pay(self.bill('2026-07-10', 100000.0), '2026-10-01')
        self.assertEqual(lines.tax_id, self.tax_atl)
        exemption.tax_id = reduced
        lines, _payment = self.pay(self.bill('2026-07-10', 100000.0), '2026-08-01')
        self.assertEqual((lines.tax_id, lines.amount), (reduced, 1500.0))
        with self.assertRaises(ValidationError):
            exemption.date_to = fields.Date.to_date('2026-06-30')

    def test_statement_and_cpr(self):
        """The quarterly statement lists the tax deducted with the NTN, the payment code and the CPR of the month,
        in the columns of IRIS; the CPR register compares the tax paid with the tax withheld."""
        self.pay(self.bill('2026-07-05', 200000.0), '2026-07-15')
        other = self.env['res.partner'].create({'name': 'Ali Traders', 'is_company': True})
        other._set_additional_identifier('PK_CN', '4210112345678')
        self.pay(self.bill('2026-08-05', 50000.0, other), '2026-08-15')
        # outside the quarter
        self.pay(self.bill('2026-10-05', 10000.0), '2026-10-06')
        cpr = self.env['om.l10n.pk.wht.cpr'].create({
            'name': 'IT-20260715-0001', 'section_id': self.section.id, 'month': fields.Date.to_date('2026-07-01'),
            'date': fields.Date.to_date('2026-08-10'), 'amount': 10000.0})
        self.assertEqual((cpr.payment_code, cpr.withheld, cpr.difference), ('64060058', 10000.0, 0.0))
        statement = self.env['om.l10n.pk.wht.statement'].create({'date_from': fields.Date.to_date('2026-08-17')})
        self.assertEqual((statement.date_from, statement.date_to, statement.date_due),
                         tuple(fields.Date.to_date(d) for d in ('2026-08-17', '2026-09-30', '2026-10-20')))
        self.assertEqual(statement.name, 'Withholding Statement Q3 2026')
        statement.action_compute()
        self.assertEqual(statement._om_rows(), [
            ['76543210', '', 'Faisalabad Textiles (Pvt) Ltd', '15/07/2026', '64060058', 200000.0, '', 10000.0],
            ['', '4210112345678', 'Ali Traders', '15/08/2026', '64060058', 50000.0, '', 2500.0],
        ])
        self.assertEqual(statement.line_ids[0].cpr_id, cpr)
        self.assertIn('ATL status not checked', statement.warning)
        # a line added by hand is kept on recompute
        statement.line_ids = [Command.create({'name': 'Exempt Co', 'date': fields.Date.to_date('2026-09-01'),
                                              'amount': 1000.0, 'exemption_code': '001', 'code': '64060058'})]
        statement.action_compute()
        self.assertEqual(len(statement.line_ids), 3)
        self.assertEqual(statement.tax_total, 12500.0)
        action = statement.action_export_xlsx()
        self.assertIn('/web/content/', action['url'])
        certificates = statement._om_certificates()
        self.assertEqual([partner.name for partner, _lines in certificates],
                         ['Ali Traders', 'Faisalabad Textiles (Pvt) Ltd'])
        self.env['ir.actions.report']._render_qweb_html('om_l10n_pk_wht.report_wht_certificate', statement.ids)
        with self.assertRaises(ValidationError):
            self.env['om.l10n.pk.wht.statement'].create({'date_from': fields.Date.to_date('2026-07-01')})
        statement.action_file()
        self.assertEqual(statement.state, 'filed')

    def test_atl_import(self):
        individual = self.env['res.partner'].create({'name': 'Sana Ahmed', 'is_company': True})
        individual._set_additional_identifier('PK_CN', '3520212345671')
        unlisted = self.env['res.partner'].create({'name': 'Unlisted Co', 'vat': '1111111-1', 'is_company': True})
        content = 'Sr,NTN,Name\n1,7654321,Faisalabad Textiles\n2,35202-1234567-1,Sana Ahmed\n'
        wizard = self.env['om.l10n.pk.atl.import'].create({
            'file': base64.b64encode(content.encode()).decode(), 'filename': 'atl.csv',
            'date': fields.Date.to_date('2026-09-01')})
        wizard.action_import()
        self.assertEqual(self.vendor.om_pk_atl_status, 'active')
        self.assertEqual(individual.om_pk_atl_status, 'active')
        self.assertEqual(unlisted.om_pk_atl_status, 'inactive')
        self.assertEqual(self.vendor.om_pk_atl_date, fields.Date.to_date('2026-09-01'))
