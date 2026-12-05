import csv
import io
from datetime import date

import openpyxl

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_ae_vat.models import trn
from .common import ae_books


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestVatReturn(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('ae')
    def setUpClass(cls):
        super().setUpClass()
        cls.books = ae_books(cls.env, cls.company_data['company'])
        cls.company = cls.books['company']
        cls.company.om_ae_vat_period = 'monthly'
        cls.vat_return = cls.env['om.l10n.ae.vat.return'].create({
            'company_id': cls.company.id, 'period_type': 'monthly', 'date_from': '2026-11-01'})
        cls.vat_return.action_compute()

    def box(self, box, vat_return=None):
        line = (vat_return or self.vat_return).line_ids.filtered(lambda line: line.box == box)
        self.assertEqual(len(line), 1, box)
        return line.base, line.vat, line.adjustment

    def adjust(self, box, value, label='adj', reason='other', when=None):
        report = self.env.ref('l10n_ae.tax_report')
        expression = report.line_ids.filtered(lambda line: line.code == 'uae_%s' % box).expression_ids.filtered(
            lambda expression: expression.label == label)
        return self.env['account.report.external.value'].create({
            'name': 'Adjustment of box %s' % box, 'company_id': self.company.id, 'date': when or '2026-11-30',
            'target_report_expression_id': expression.id, 'value': value, 'om_ae_reason': reason})

    def close_taxes(self, vat_return=None):
        vat_return = vat_return or self.vat_return
        action = vat_return.action_close_taxes()
        accounts = self.env['account.account'].search([('company_ids', 'in', self.company.id)], limit=2)
        wizard = self.env[action['res_model']].with_context(action['context']).create({
            'journal_id': self.company_data['default_journal_misc'].id,
            'payable_account_id': accounts[0].id, 'receivable_account_id': accounts[1].id})
        wizard.action_close()

    def test_boxes_follow_the_tax_report(self):
        self.assertEqual(self.box('1a'), (4000.0, 200.0, 0.0))
        # Dubai: two invoices less the credit note
        self.assertEqual(self.box('1b'), (11000.0, 550.0, 0.0))
        self.assertEqual(self.box('3'), (2000.0, 100.0, 0.0))
        self.assertEqual(self.box('4')[0], 3000.0)
        self.assertEqual(self.box('5')[0], 1000.0)
        self.assertEqual(self.box('6'), (8000.0, 400.0, 0.0))
        self.assertEqual(self.box('8')[:2], (29000.0, 1250.0))
        self.assertEqual(self.box('9'), (6000.0, 300.0, 0.0))
        self.assertEqual(self.box('10'), (10000.0, 500.0, 0.0))
        self.assertEqual(self.box('11')[:2], (16000.0, 800.0))
        self.assertEqual(self.box('14')[1], 450.0)
        self.assertEqual(self.vat_return.payable, 450.0)
        # the same figures as the Tax Return by grid of the PDF reports
        grid = self.env['report.accounting_pdf_reports.report_tax_grid'].get_lines(
            self.env.ref('l10n_ae.tax_report'),
            {'date_from': '2026-11-01', 'date_to': '2026-11-30', 'target_move': 'posted',
             'used_context': {'company_id': self.company.id}})
        figures = [(line['name'], [round(cell['value'] or 0.0, 2) for cell in line['values']]) for line in grid]
        stored = [(line.name, [line.base, line.vat, line.adjustment]) for line in self.vat_return.line_ids]
        self.assertEqual(stored, figures)

    def test_drill_down_to_journal_items(self):
        line = self.vat_return.line_ids.filtered(lambda line: line.box == '1b')
        items = self.env['account.move.line'].search(line.action_open_items()['domain'])
        self.assertEqual(items.move_id, self.books['inv_du'] | self.books['inv_sh'] | self.books['cn_du'])
        self.assertFalse(self.vat_return.line_ids.filtered(lambda line: line.box == '8').can_drill)

    def test_adjustments_are_core_external_values(self):
        self.adjust('1b', -50.0, reason='bad_debt')
        self.adjust('9', 20.0, reason='apportionment')
        # box 7 is adjusted on its amount; its VAT is 5 % of it
        self.adjust('7', 1000.0, label='base', reason='customs')
        # an adjustment of another period is left out
        self.adjust('9', 999.0, when='2026-10-31')
        self.assertEqual(self.vat_return.adjustment_count, 3)
        action = self.vat_return.action_open_adjustments()
        self.assertEqual(self.env[action['res_model']].search_count(action['domain']), 3)
        self.assertEqual(action['context']['default_date'], date(2026, 11, 30))
        # the stored figures are those of the last computation: the filing sees the change
        self.assertIn('1b', self.vat_return._om_differences())
        self.vat_return.action_compute()
        self.assertEqual(self.box('1b')[2], -50.0)
        self.assertEqual(self.box('7')[:2], (1000.0, 50.0))
        self.assertEqual(self.box('9')[2], 20.0)
        # 12 = output tax + its adjustments, 13 = input tax + its adjustment
        self.assertEqual(self.box('12')[1], 1250.0 + 50.0 - 50.0)
        self.assertEqual(self.box('13')[1], 820.0)
        self.assertEqual(self.vat_return.payable, 430.0)

    def test_quarterly_stagger(self):
        self.company.write({'om_ae_vat_period': 'quarterly', 'om_ae_vat_first_month': '2'})
        Return = self.env['om.l10n.ae.vat.return']
        self.assertEqual(Return._om_period_start(self.company, date(2026, 7, 15), 'quarterly'), date(2026, 5, 1))
        self.assertEqual(Return._om_period_start(self.company, date(2026, 1, 15), 'quarterly'), date(2025, 11, 1))
        quarter = Return.create({'company_id': self.company.id, 'period_type': 'quarterly',
                                 'date_from': '2026-11-01'})
        self.assertEqual((quarter.date_to, quarter.due_date), (date(2027, 1, 31), date(2027, 2, 28)))
        with self.assertRaises(ValidationError):
            Return.create({'company_id': self.company.id, 'period_type': 'quarterly', 'date_from': '2026-10-01'})
        quarter.action_compute()
        self.assertEqual(self.box('1b', quarter)[:2], (11000.0, 550.0))

    def test_filing_needs_the_tax_closing(self):
        self.vat_return.write({'fta_reference': '230000123456', 'filing_date': '2026-12-20'})
        with self.assertRaisesRegex(UserError, 'Close the taxes'):
            self.vat_return.action_file()
        self.close_taxes()
        self.assertEqual(self.company.tax_lock_date, date(2026, 11, 30))
        self.assertTrue(self.vat_return.period_closed)
        # the closing entry moves the tax accounts only: the boxes do not change
        self.vat_return.action_file()
        self.assertEqual(self.vat_return.state, 'filed')
        with self.assertRaises(UserError):
            self.vat_return.action_compute()
        with self.assertRaises(UserError):
            self.vat_return.refund_request = True
        with self.assertRaises(UserError):
            self.vat_return.unlink()
        # the adjustments of a filed period are locked too
        with self.assertRaisesRegex(UserError, 'filed'):
            self.adjust('9', 10.0)
        user = self.env['res.users'].create({
            'name': 'Bookkeeper', 'login': 'ae_bookkeeper', 'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set(self.env.ref('account.group_account_user').ids)]})
        with self.assertRaises(UserError):
            self.vat_return.with_user(user).action_draft()
        self.vat_return.action_draft()
        self.assertEqual(self.vat_return.state, 'draft')
        self.adjust('9', 10.0)

    def test_filing_refuses_changed_books(self):
        self.vat_return.write({'fta_reference': '230000123456', 'filing_date': '2026-12-20'})
        late = self.books['inv_az'].copy({'invoice_date': '2026-11-25', 'date': '2026-11-25'})
        late.action_post()
        self.close_taxes()
        with self.assertRaisesRegex(UserError, '1a'):
            self.vat_return.action_file()
        self.vat_return.action_compute()
        self.vat_return.action_file()
        self.assertEqual(self.box('1a')[:2], (8000.0, 400.0))

    def test_checks(self):
        Move = self.env['account.move'].with_company(self.company)
        tax = self.env['account.chart.template'].with_company(self.company).ref
        dubai = tax('uae_sale_tax_5_dubai')
        product = self.books['product']

        def document(move_type, partner, tax, price=100.0, post=True, **values):
            move = Move.create({
                'move_type': move_type, 'partner_id': partner.id, 'invoice_date': '2026-11-15',
                'invoice_line_ids': [Command.create({'product_id': product.id, 'price_unit': price,
                                                     'tax_ids': [Command.set(tax.ids)]})], **values})
            if post:
                move.action_post()
            return move

        short_trn = self.env['res.partner'].create({
            'name': 'Short TRN LLC', 'vat': '1001234', 'country_id': self.env.ref('base.ae').id,
            'state_id': self.env.ref('base.state_ae_du').id})
        big = document('out_invoice', short_trn, dubai, price=20000.0)
        foreign = document('out_invoice', self.books['us_customer'], dubai)
        domestic_rc = document('in_invoice', self.books['du_vendor'], tax('uae_purchase_tax_reverse_charge'),
                               ref='DS-1')
        import_no_ref = document('in_invoice', self.books['cn_vendor'], tax('uae_purchase_postponed_tax'))
        refund = document('out_refund', self.books['du_trading'], dubai)
        out_of_scope = document('out_invoice', self.books['du_trading'], tax('uae_out_of_scope'))
        draft = document('out_invoice', self.books['du_trading'], dubai, post=False)
        self.vat_return.action_run_checks()
        found = {(check.code, check.move_id) for check in self.vat_return.check_ids}
        expected = {
            ('emirate_mismatch', self.books['inv_sh']),
            ('partner_trn', big), ('full_invoice', big),
            ('foreign_emirate', foreign),
            ('domestic_reverse_charge', domestic_rc),
            ('import_reference', import_no_ref),
            ('refund_origin', refund),
            ('no_box', out_of_scope),
            ('draft', draft),
        }
        self.assertEqual(found - {('tax_closing', self.env['account.move'])}, expected)
        self.assertEqual(self.vat_return.error_count, 0)
        action = self.vat_return.check_ids.filtered(lambda check: check.move_id == big)[:1].action_open()
        self.assertEqual((action['res_model'], action['res_id']), ('account.move', big.id))
        # a missing company TRN blocks the filing
        self.company.vat = False
        self.vat_return.write({'fta_reference': '230000123456', 'filing_date': '2026-12-20'})
        with self.assertRaisesRegex(UserError, 'Tax Registration Number'):
            self.vat_return.action_file()

    def test_trn_format(self):
        self.assertEqual(trn.problem('100-1234-5678-9003'), None)
        self.assertEqual(trn.problem('100 123 456 789 003'), None)
        self.assertEqual(trn.problem(''), 'missing')
        self.assertEqual(trn.problem('10012345678900'), 'format')
        self.assertEqual(trn.problem('AE100123456789003'), 'format')
        partner = self.books['du_trading']
        self.assertFalse(partner.om_ae_trn_warning)
        partner.vat = '12345'
        self.assertTrue(partner.om_ae_trn_warning)
        foreign = self.env['res.partner'].new({'name': 'GmbH', 'country_id': self.env.ref('base.de').id,
                                                'vat': '12345'})
        self.assertFalse(foreign.om_ae_trn_warning)

    def test_excel_and_pdf(self):
        self.adjust('9', 20.0, reason='apportionment')
        self.vat_return.action_compute()
        action = self.vat_return.action_export_xlsx()
        self.assertIn('VAT201_100123456700003_202611.xlsx', action['url'])
        workbook = openpyxl.load_workbook(io.BytesIO(self.vat_return.xlsx_file.content))
        self.assertEqual(workbook.sheetnames, ['VAT 201', 'Transactions', 'Adjustments', 'Checks'])
        boxes = {row[0]: row[2:5] for row in workbook['VAT 201'].iter_rows(values_only=True) if row[0]}
        self.assertEqual(boxes['1b'], (11000.0, 550.0, 0.0))
        self.assertEqual(boxes['9'], (6000.0, 300.0, 20.0))
        transactions = list(workbook['Transactions'].iter_rows(min_row=2, values_only=True))
        box_1b = [row for row in transactions if row[0] == '1b']
        self.assertEqual(round(sum(row[8] for row in box_1b), 2), 11000.0)
        self.assertEqual(round(sum(row[9] for row in box_1b), 2), 550.0)
        self.assertEqual(list(workbook['Adjustments'].iter_rows(min_row=2, values_only=True))[0][4], 20.0)
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_l10n_ae_vat.report_vat_return', self.vat_return.ids)[0].decode()
        self.assertIn('VAT 201 Nov 2026', html)
        self.assertIn('Standard rated supplies', html)

    def test_fta_audit_file(self):
        wizard = self.env['om.l10n.ae.faf.wizard'].create({
            'company_id': self.company.id, 'date_from': '2026-11-01', 'date_to': '2026-11-30'})
        wizard.action_generate()
        self.assertEqual(wizard.faf_filename, 'FAF_100123456700003_20261101_20261130.csv')
        rows = list(csv.reader(io.StringIO(wizard.faf_file.content.decode('utf-8-sig'))))
        titles = [row[0] for row in rows if len(row) == 1]
        self.assertEqual(titles, ['Company Information Table', 'Purchase Listing Table', 'Supply Listing Table',
                                  'General Ledger Table'])

        def table(title):
            start = rows.index([title])
            header = rows[start + 1]
            body = []
            for row in rows[start + 2:]:
                if not row or len(row) != len(header):
                    return header, body, row
                body.append(dict(zip(header, row)))
            return header, body, []

        _header, company, _total = table('Company Information Table')
        self.assertEqual((company[0]['TRN'], company[0]['PeriodStart']), ('100123456700003', '01/11/2026'))
        _header, purchases, total = table('Purchase Listing Table')
        self.assertEqual({row['TaxCode'] for row in purchases}, {'SR', 'RC', 'IM'})
        import_row = next(row for row in purchases if row['TaxCode'] == 'IM')
        self.assertEqual((import_row['PermitNo'], import_row['PurchaseValueAED'], import_row['VATValueAED']),
                         ('101-2026-0045678', '8000.00', '400.00'))
        totals = rows[rows.index(total) + 1]
        self.assertEqual(totals, ['16000.00', '800.00', '3'])
        _header, supplies, total = table('Supply Listing Table')
        credit_note = next(row for row in supplies if row['TransactionID'] == self.books['cn_du'].name)
        self.assertEqual((credit_note['SupplyValueAED'], credit_note['VATValueAED']), ('-1000.00', '-50.00'))
        self.assertEqual({row['TaxCode'] for row in supplies}, {'SR', 'ZR', 'EX'})
        self.assertEqual(rows[rows.index(total) + 1], ['19000.00', '750.00', '6'])
        _header, ledger, total = table('General Ledger Table')
        totals = rows[rows.index(total) + 1]
        self.assertEqual(totals[0], totals[1])
        self.assertEqual(totals[3], 'AED')
