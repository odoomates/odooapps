import io
import zipfile

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.accounting_pdf_reports.report.report_tax_grid import _Evaluator
from odoo.addons.om_l10n_sa_vat.tests.common import sa_vat_books


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestSaVatReturn(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('sa')
    def setUpClass(cls):
        super().setUpClass()
        cls.books = sa_vat_books(cls.env, cls.company_data['company'])
        cls.company = cls.books['company']
        Return = cls.env['om.l10n.sa.vat.return']
        cls.october = Return.create({'company_id': cls.company.id, 'date_from': '2026-10-01'})
        cls.october.action_compute()
        cls.october.write({'reference': 'ZATCA-OCT', 'filing_date': '2026-11-20'})
        cls.october.action_file()
        cls.november = Return.create({'company_id': cls.company.id, 'date_from': '2026-11-01'})
        cls.november.action_compute()

    def line(self, code, record=None):
        return (record or self.november).line_ids.filtered(lambda line: line.box == code)

    def box(self, code, record=None):
        line = (record or self.november).line_ids.filtered(lambda line: line.box == code)
        return line.base, line.adjustment, line.tax

    def test_boxes(self):
        # B2B sale, sale without VAT number, November credit note; the credit note of the October invoice
        # (October filed) goes to the Adjustment column
        self.assertEqual(self.box('1'), (10300.0, -1000.0, 1395.0))
        # government customer: box 1.2, not box 1
        self.assertEqual(self.box('1.2'), (4000.0, 0.0, 600.0))
        # box 2 prints as a sale (no minus in the report of the localization)
        self.assertEqual(self.box('2'), (2000.0, 0.0, 0.0))
        self.assertEqual(self.box('3'), (3000.0, 0.0, 0.0))
        self.assertEqual(self.box('4'), (5000.0, 0.0, 0.0))
        self.assertEqual(self.box('5'), (1000.0, 0.0, 0.0))
        self.assertEqual(self.box('6'), (25300.0, -1000.0, 1995.0))
        self.assertEqual(self.box('7'), (6000.0, 0.0, 900.0))
        # import: the VAT paid at customs
        self.assertEqual(self.box('8'), (8000.0, 0.0, 1200.0))
        # reverse charge: the VAT once, not the input and the output netted to zero
        self.assertEqual(self.box('9'), (2000.0, 0.0, 300.0))
        self.assertEqual(self.box('10'), (500.0, 0.0, 0.0))
        self.assertEqual(self.box('11'), (700.0, 0.0, 0.0))
        self.assertEqual(self.box('12'), (17200.0, 0.0, 2400.0))
        # VAT due: the reverse charge is output VAT and input VAT at once (nets to zero)
        self.assertEqual(self.box('13')[2], -105.0)
        self.assertEqual(self.box('16')[2], -105.0)
        self.assertEqual(self.november.net_vat, -105.0)
        self.assertEqual(self.november.date_due, fields.Date.to_date('2026-12-31'))

    def test_same_scope_as_the_tax_grid(self):
        """The boxes hold the journal items of the tax grids of l10n_sa's VAT Return, nothing more or less."""
        report = self.env.ref('l10n_sa.tax_report_vat_filing')
        evaluator = _Evaluator(self.env, report, {
            'date_from': '2026-11-01', 'date_to': '2026-11-30', 'target_move': 'posted',
            'used_context': {'company_id': self.company.id}})

        def grid(code, label):
            return evaluator.value(evaluator.by_code[(report.id, code, label)])

        amount, adjustment, vat = self.box('1')
        amount_12, _adjustment_12, vat_12 = self.box('1.2')
        self.assertAlmostEqual(amount + adjustment + amount_12, grid('sa_1', 'base'))
        self.assertAlmostEqual(vat + vat_12, grid('sa_1', 'tax'))
        self.assertAlmostEqual(self.box('2')[0], -grid('sa_2', 'base'))
        for box in ('3', '4', '5', '7', '8', '10', '11'):
            self.assertAlmostEqual(self.box(box)[0], grid('sa_%s' % box, 'base'), msg=box)
        self.assertAlmostEqual(self.box('9')[0], grid('sa_9', 'base'))

    def test_edited_box_is_kept(self):
        line = self.november.line_ids.filtered(lambda line: line.box == '7')
        line.write({'tax': 850.0, 'note': 'Input VAT of a car not deductible'})
        self.assertTrue(line.is_manual)
        self.assertEqual(self.box('12')[2], 2350.0)
        self.assertEqual(self.box('16')[2], -55.0)
        self.november.action_compute()
        self.assertEqual(self.box('7'), (6000.0, 0.0, 850.0))
        self.assertEqual(line.computed_tax, 900.0)
        line.action_reset_to_computed()
        self.assertEqual(self.box('7'), (6000.0, 0.0, 900.0))
        with self.assertRaises(UserError):
            self.november.line_ids.filtered(lambda line: line.box == '6').write({'base': 1.0})

    def test_adjustments(self):
        self.env['om.l10n.sa.vat.adjustment'].create({
            'return_id': self.november.id, 'line_id': self.line('1').id, 'reason': 'bad_debt', 'adjustment': -800.0,
            'tax': -120.0})
        self.assertEqual(self.box('1'), (10300.0, -1800.0, 1275.0))
        self.assertEqual(self.box('6'), (25300.0, -1800.0, 1875.0))
        self.assertEqual(self.box('16')[2], -225.0)
        # kept when computed again
        self.november.action_compute()
        self.assertEqual(self.box('1'), (10300.0, -1800.0, 1275.0))
        self.november.adjustment_ids.unlink()
        self.assertEqual(self.box('1'), (10300.0, -1000.0, 1395.0))

    def test_corrections_box_14(self):
        Correction = self.env['om.l10n.sa.vat.correction']
        with self.assertRaises(ValidationError):
            Correction.create({'return_id': self.november.id, 'period_date': '2026-09-15', 'box': '1',
                               'vat_amount': 15000.0})
        with self.assertRaises(ValidationError):
            Correction.create({'return_id': self.november.id, 'period_date': '2026-11-15', 'box': '1',
                               'vat_amount': 100.0})
        Correction.create({'return_id': self.november.id, 'period_date': '2026-09-15', 'box': '7',
                           'vat_amount': 2000.0})
        self.assertEqual(self.box('14')[2], 2000.0)
        self.assertEqual(self.box('16')[2], 1895.0)

    def test_credit_carried_forward(self):
        Return = self.env['om.l10n.sa.vat.return']
        self.november.write({'reference': 'ZATCA-NOV', 'filing_date': '2026-12-20'})
        self.november.action_file()
        december = Return.create({'company_id': self.company.id, 'date_from': '2026-12-01'})
        december.action_compute()
        self.assertEqual(self.box('15', december)[2], -105.0)
        self.assertEqual(self.box('16', december)[2], -105.0)
        # a refund was asked for the credit: nothing carried forward
        self.november.action_draft()
        self.november.refund_requested = True
        self.november.action_file()
        december.action_compute()
        self.assertEqual(self.box('15', december)[2], 0.0)

    def test_checks(self):
        books = self.books
        partners, taxes = books['partners'], books['taxes']

        def bill(partner, lines, ref=None):
            move = self.env['account.move'].create({
                'move_type': 'in_invoice', 'partner_id': partner.id, 'invoice_date': '2026-11-20', 'ref': ref,
                'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': price,
                                                     'tax_ids': [Command.set(tax.ids)]}) for tax, price in lines]})
            move.action_post()
            return move

        saudi_reverse_charge = bill(partners['vendor'], [(taxes['reverse_charge'], 100.0)], ref='R-1')
        import_without_vat = bill(partners['foreign_vendor'], [(taxes['import_base'], 100.0)])
        export_saudi = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': partners['b2b'].id, 'invoice_date': '2026-11-21',
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 100.0,
                                                 'tax_ids': [Command.set(taxes['export'].ids)]})]})
        export_saudi.action_post()
        note = self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': partners['b2b'].id, 'invoice_date': '2026-11-22',
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 50.0,
                                                 'tax_ids': [Command.set(taxes['sale_15'].ids)]})]})
        note.action_post()
        self.november.action_run_checks()
        found = {(check.code, check.move_id) for check in self.november.check_ids}
        moves = books['moves']
        self.assertIn(('vat_missing', moves['no_vat']), found)
        self.assertIn(('reverse_charge_saudi', saudi_reverse_charge), found)
        self.assertIn(('import_vat', import_without_vat), found)
        self.assertIn(('import_reference', import_without_vat), found)
        self.assertIn(('export_address', export_saudi), found)
        self.assertIn(('note_origin', note), found)
        self.assertIn(('note_reason', note), found)
        # the documents that are right are not listed
        for name in ('b2b', 'gov', 'export', 'import', 'reverse_charge', 'refund_october'):
            self.assertFalse([check for check, move in found if move == moves[name]], name)
        # open errors block the filing until they are reviewed
        self.november.write({'reference': 'ZATCA-NOV', 'filing_date': '2026-12-20'})
        with self.assertRaises(UserError):
            self.november.action_file()
        self.assertEqual(self.november.state, 'draft')
        self.november.check_ids.filtered(lambda check: check.severity == 'error').action_mark_reviewed()
        self.november.action_file()
        self.assertEqual(self.november.state, 'filed')
        # reviewed checks stay reviewed when the checks run again
        self.assertFalse(self.november.error_count)

    def test_document_entered_after_filing(self):
        # filed before this transaction started (records created in a test share the time of the transaction)
        self.october.filed_on = '2026-11-20 08:00:00'
        late = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.books['partners']['b2b'].id,
            'invoice_date': '2026-10-25', 'date': '2026-10-25',
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 100.0,
                                                 'tax_ids': [Command.set(self.books['taxes']['sale_15'].ids)]})]})
        late.action_post()
        self.november.action_run_checks()
        self.assertIn(('after_filing', late), {(check.code, check.move_id) for check in self.november.check_ids})

    def test_filed_return_is_locked(self):
        self.assertEqual(self.october.state, 'filed')
        with self.assertRaises(UserError):
            self.october.write({'date_from': '2026-09-01'})
        with self.assertRaises(UserError):
            self.october.line_ids[0].write({'base': 1.0})
        with self.assertRaises(UserError):
            self.env['om.l10n.sa.vat.adjustment'].create({
                'return_id': self.october.id, 'line_id': self.line('1', self.october).id, 'reason': 'other',
                'adjustment': 1.0})
        with self.assertRaises(UserError):
            self.october.unlink()
        # filing proposes the tax closing of the period, which sets the tax lock date
        self.november.write({'reference': 'ZATCA-NOV', 'filing_date': '2026-12-20'})
        self.november.action_run_checks()
        self.november.check_ids.write({'reviewed': True})
        action = self.november.action_file()
        self.assertEqual(action['res_model'], 'account.tax.closing.wizard')
        self.assertEqual(action['context']['default_date_to'], self.november.date_to)

    def test_period(self):
        Return = self.env['om.l10n.sa.vat.return']
        with self.assertRaises(ValidationError):
            Return.create({'company_id': self.company.id, 'date_from': '2026-11-02'})
        with self.assertRaises(ValidationError):
            Return.create({'company_id': self.company.id, 'date_from': '2026-02-01', 'period_type': 'quarterly'})
        quarter = Return.create({'company_id': self.company.id, 'date_from': '2026-01-01', 'period_type': 'quarterly'})
        self.assertEqual((quarter.date_to, quarter.date_due),
                         (fields.Date.to_date('2026-03-31'), fields.Date.to_date('2026-04-30')))
        with self.assertRaises(ValidationError):
            Return.create({'company_id': self.company.id, 'date_from': '2026-10-01', 'period_type': 'quarterly'})

    def test_files(self):
        self.november.action_export_xlsx()
        with zipfile.ZipFile(io.BytesIO(self.november.xlsx_file.content)) as book:
            workbook = book.read('xl/workbook.xml').decode()
            strings = book.read('xl/sharedStrings.xml').decode()
        for sheet in ('VAT Return', 'Transactions', 'Adjustments', 'Checks'):
            self.assertIn('name="%s"' % sheet, workbook)
        self.assertIn('Najd Contracting', strings)
        listing = self.env['om.l10n.sa.vat.audit.listing'].create({
            'company_id': self.company.id, 'date_from': '2026-11-01', 'date_to': '2026-11-30'})
        data = listing._om_data()
        self.assertEqual(len(data['sales']), 9)
        self.assertEqual(len(data['purchases']), 5)
        refund = next(row for row in data['sales'] if row['type'] == 'Credit Note' and row['origin'])
        self.assertLess(refund['total'], 0)
        listing.action_generate()
        self.assertTrue(listing.xlsx_filename.endswith('.xlsx'))
