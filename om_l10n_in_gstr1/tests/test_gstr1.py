import io
import json
import zipfile

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_in_gstr1.models import gstin as gstin_tools
from odoo.addons.om_l10n_in_gstr1.tests.common import gst_books


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGstr1(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('in')
    def setUpClass(cls):
        super().setUpClass()
        cls.books = gst_books(cls.env, cls.company_data['company'])
        cls.company = cls.books['company']
        cls.gstr1 = cls.env['om.l10n.in.gstr1'].create({'company_id': cls.company.id, 'date_from': '2026-11-01'})
        cls.gstr1.action_compute()

    def lines(self, section, **filters):
        lines = self.gstr1.line_ids.filtered(lambda line: line.section == section)
        for name, value in filters.items():
            lines = lines.filtered(lambda line: line[name] == value)
        return lines

    def amounts(self, lines, names=('taxable_value', 'igst', 'cgst', 'sgst', 'cess')):
        return tuple(round(sum(lines.mapped(name)), 2) for name in names)

    def doc(self, section, key):
        return self.lines(section).filtered(lambda line: line.move_id == self.books[key])

    # ------------------------------------------------------------------
    # GSTIN
    # ------------------------------------------------------------------

    def test_gstin_check_digit(self):
        self.assertIsNone(gstin_tools.problem('27AAPFU0939F1ZV'))
        self.assertEqual(gstin_tools.problem('27AAPFU0939F1ZX'), 'checksum')
        self.assertEqual(gstin_tools.problem('27AAPFU0939F1'), 'format')
        self.assertEqual(gstin_tools.problem(False), 'missing')
        self.assertEqual(gstin_tools.state_code('32AAFCO1234A1ZA'), '32')

    # ------------------------------------------------------------------
    # Sections
    # ------------------------------------------------------------------

    def test_b2b(self):
        intra = self.doc('b2b', 'inv_b2b_intra')
        self.assertEqual(self.amounts(intra), (10000.0, 0.0, 900.0, 900.0, 0.0))
        self.assertEqual((intra.doc_type, intra.reverse_charge, intra.pos_state_id.l10n_in_tin, intra.doc_value),
                         ('R', False, '32', 11800.0))
        inter = self.doc('b2b', 'inv_b2b_inter')
        self.assertEqual(sorted((line.rate, line.taxable_value, line.igst) for line in inter),
                         [(5.0, 5000.0, 250.0), (18.0, 20000.0, 3600.0)])
        self.assertEqual(set(inter.mapped('doc_value')), {28850.0})
        rcm = self.doc('b2b', 'inv_b2b_rcm')
        self.assertEqual((rcm.reverse_charge, rcm.doc_type, rcm.taxable_value, rcm.igst), (True, 'R', 8000.0, 1440.0))
        self.assertEqual(self.amounts(self.doc('b2b', 'inv_comp')), (7000.0, 1260.0, 0.0, 0.0, 0.0))

    def test_sez_and_deemed_export(self):
        wp, wop = self.doc('b2b', 'inv_sez_wp'), self.doc('b2b', 'inv_sez_wop')
        self.assertEqual((wp.doc_type, wp.taxable_value, wp.igst), ('SEWP', 15000.0, 2700.0))
        self.assertEqual((wop.doc_type, wop.taxable_value, wop.igst, wop.rate), ('SEWOP', 12000.0, 0.0, 18.0))
        self.assertEqual(wp.supply_type, 'inter')
        deemed = self.doc('b2b', 'inv_deemed')
        self.assertEqual((deemed.doc_type, *self.amounts(deemed)), ('DE', 6000.0, 0.0, 540.0, 540.0, 0.0))

    def test_b2cl_b2cs(self):
        b2cl = self.lines('b2cl')
        self.assertEqual(b2cl.move_id, self.books['inv_b2cl'])
        self.assertEqual(self.amounts(b2cl), (150000.0, 27000.0, 0.0, 0.0, 0.0))
        self.assertEqual(b2cl.pos_state_id.l10n_in_tin, '29')
        # B2CS: by place of supply and rate, the intra-state credit note netted
        b2cs = {(line.pos_state_id.l10n_in_tin, line.rate, line.supply_type): self.amounts(line)
                for line in self.lines('b2cs')}
        self.assertEqual(b2cs, {
            ('29', 18.0, 'inter'): (5000.0, 900.0, 0.0, 0.0, 0.0),
            ('32', 18.0, 'intra'): (2000.0, 0.0, 180.0, 180.0, 0.0),
            ('32', 5.0, 'intra'): (2000.0, 0.0, 50.0, 50.0, 0.0),
        })

    def test_credit_and_debit_notes(self):
        credit = self.doc('cdnr', 'cn_b2b')
        self.assertEqual((credit.note_type, credit.gstin, *self.amounts(credit)),
                         ('C', self.books['reg_ka'].vat, 2000.0, 360.0, 0.0, 0.0, 0.0))
        self.assertEqual(credit.doc_value, 2360.0)
        debit = self.doc('cdnr', 'dn_b2b')
        self.assertEqual((debit.note_type, *self.amounts(debit)), ('D', 500.0, 0.0, 45.0, 45.0, 0.0))
        cdnur = self.doc('cdnur', 'cn_b2cl')
        self.assertEqual((cdnur.doc_type, cdnur.note_type, *self.amounts(cdnur)),
                         ('B2CL', 'C', 10000.0, 1800.0, 0.0, 0.0, 0.0))

    def test_exports(self):
        wpay, wopay = self.doc('exp', 'inv_exp_wp'), self.doc('exp', 'inv_exp_wop')
        self.assertEqual((wpay.doc_type, wpay.taxable_value, wpay.igst, wpay.port_code, wpay.shipping_bill_number),
                         ('WPAY', 50000.0, 9000.0, 'INCOK1', '1234567'))
        self.assertEqual((wopay.doc_type, wopay.taxable_value, wopay.igst, wopay.rate), ('WOPAY', 40000.0, 0.0, 18.0))
        self.assertIn('shipping bill', wopay.issues)

    def test_nil_exempt_non_gst(self):
        nil = {line.nil_supply_type: (line.nil_amount, line.exempt_amount, line.non_gst_amount)
               for line in self.lines('nil')}
        self.assertEqual(nil, {
            'INTRAB2B': (0.0, 4000.0, 0.0),
            'INTRB2C': (2500.0, 0.0, 0.0),
            'INTRAB2C': (0.0, 0.0, 1500.0),
        })

    def test_hsn_summary(self):
        b2b = {(line.hsn_code, line.rate): (line.quantity, *self.amounts(line)) for line in self.lines('hsn_b2b')}
        # registered: B2B, SEZ, deemed export, CDNR (credit note negative), debit note
        self.assertEqual(b2b[('84713010', 18.0)], (68.0, 68000.0, 7200.0, 1440.0, 1440.0, 0.0))
        self.assertEqual(b2b[('998314', 18.0)], (2.0, 8500.0, 1440.0, 45.0, 45.0, 0.0))
        self.assertEqual(b2b[('100630', 0.0)], (80.0, 4000.0, 0.0, 0.0, 0.0, 0.0))
        b2c = {(line.hsn_code, line.rate): (line.quantity, *self.amounts(line)) for line in self.lines('hsn_b2c')}
        self.assertEqual(b2c[('84713010', 18.0)], (197.0, 197000.0, 35100.0, 180.0, 180.0, 0.0))
        self.assertEqual(b2c[('100630', 0.0)][1], 2500.0, "nil rated in, non-GST supplies out")
        self.assertEqual({line.hsn_code: line.uqc for line in self.lines('hsn_b2b')}['998314'], 'NA')
        self.assertEqual({line.hsn_code: line.uqc for line in self.lines('hsn_b2b')}['84713010'], 'UNT')

    def test_documents_issued(self):
        docs = {line.doc_nature: line for line in self.lines('doc')}
        self.assertEqual((docs['1'].total_count, docs['1'].cancelled_count, docs['1'].net_count), (16, 1, 15))
        self.assertEqual(docs['1'].serial_from, self.books['inv_b2b_intra'].name)
        self.assertEqual(docs['1'].serial_to, self.books['inv_cancel'].name)
        self.assertEqual((docs['5'].total_count, docs['5'].cancelled_count), (3, 0))
        self.assertEqual(docs['4'].total_count, 1)

    def test_cancelled_and_purchases_left_out(self):
        moves = self.gstr1.line_ids.move_ids | self.gstr1.line_ids.move_id
        self.assertNotIn(self.books['bill_intra'], moves)
        self.assertNotIn(self.books['inv_cancel'], self.gstr1.line_ids.filtered(lambda l: l.section != 'doc').move_ids)

    # ------------------------------------------------------------------
    # Checks, edits, files, states
    # ------------------------------------------------------------------

    def test_checks(self):
        self.assertEqual(self.gstr1.error_count, 0, self.gstr1.check_html)
        line = self.doc('b2b', 'inv_b2b_intra')
        line.gstin = '32AABCK1111A1ZZ'
        self.assertTrue(line.has_error)
        line.gstin = self.books['reg_kl'].vat
        line.pos_state_id = self.env.ref('base.state_in_ka')
        self.assertIn('CGST/SGST', line.issues)
        hsn = self.lines('hsn_b2b')[:1]
        hsn.hsn_code = '8471'
        self.assertTrue(hsn.has_error, "6 digits required for the company")
        hsn.hsn_code = '84713'
        self.assertIn('4, 6 or 8 digits', hsn.issues)
        self.assertGreater(self.gstr1.error_count, 0)
        with self.assertRaises(UserError):
            self.gstr1.action_generate_files()

    def test_company_gstin_state(self):
        self.company.state_id = self.env.ref('base.state_in_ka')
        self.gstr1.invalidate_recordset(['check_html', 'error_count'])
        self.assertIn('starts with 32', self.gstr1.check_html)

    def test_manual_lines_kept(self):
        line = self.doc('b2b', 'inv_b2b_intra')
        line.taxable_value = 9999.0
        self.assertTrue(line.is_manual)
        advance = self.env['om.l10n.in.gstr1.line'].create({
            'return_id': self.gstr1.id, 'section': 'at', 'pos_state_id': self.env.ref('base.state_in_ka').id,
            'rate': 18.0, 'taxable_value': 10000.0, 'igst': 1800.0, 'supply_type': 'inter'})
        self.gstr1.action_compute()
        self.assertTrue(line.exists())
        self.assertEqual(len(self.doc('b2b', 'inv_b2b_intra')), 1, "the computed row is not added again")
        self.assertEqual(line.taxable_value, 9999.0)
        self.assertTrue(advance.exists())
        self.assertEqual(len(self.lines('b2cl')), 1)

    def test_drill_to_documents(self):
        action = self.doc('b2b', 'inv_b2b_intra').action_view_moves()
        self.assertEqual((action['res_model'], action['res_id']), ('account.move', self.books['inv_b2b_intra'].id))
        action = self.lines('hsn_b2c').filtered(lambda line: line.hsn_code == '84713010').action_view_moves()
        moves = self.env['account.move'].search(action['domain'])
        self.assertIn(self.books['inv_b2cl'], moves)
        self.assertIn(self.books['cn_b2cl'], moves)

    def test_json(self):
        data = self.gstr1._om_json_data()
        self.assertEqual((data['gstin'], data['fp']), (self.company.vat, '112026'))
        b2b = {entry['ctin']: entry['inv'] for entry in data['b2b']}
        invoice = b2b[self.books['reg_ka'].vat][0]
        self.assertEqual(invoice['inum'], self.books['inv_b2b_inter'].name)
        self.assertEqual((invoice['idt'], invoice['val'], invoice['pos'], invoice['rchrg'], invoice['inv_typ']),
                         ('03-11-2026', 28850.0, '29', 'N', 'R'))
        self.assertEqual([item['itm_det']['rt'] for item in invoice['itms']], [5, 18])
        sez = b2b[self.books['sez'].vat]
        self.assertEqual(sorted(inv['inv_typ'] for inv in sez), ['SEWOP', 'SEWP'])
        self.assertEqual(data['b2cl'][0]['pos'], '29')
        self.assertNotIn('camt', data['b2cl'][0]['inv'][0]['itms'][0]['itm_det'])
        b2cs = {(row['sply_ty'], row['pos'], row['rt']): row for row in data['b2cs']}
        self.assertEqual(b2cs['INTRA', '32', 18]['camt'], 180.0)
        self.assertNotIn('iamt', b2cs['INTRA', '32', 18])
        self.assertEqual(b2cs['INTER', '29', 18]['typ'], 'OE')
        notes = {note['nt_num']: note for entry in data['cdnr'] for note in entry['nt']}
        self.assertEqual(notes[self.books['cn_b2b'].name]['ntty'], 'C')
        self.assertEqual(notes[self.books['dn_b2b'].name]['ntty'], 'D')
        self.assertEqual(data['cdnur'][0]['typ'], 'B2CL')
        exports = {entry['exp_typ']: entry['inv'] for entry in data['exp']}
        self.assertEqual(exports['WPAY'][0]['sbpcode'], 'INCOK1')
        self.assertEqual(exports['WPAY'][0]['sbdt'], '12-11-2026')
        self.assertEqual(exports['WOPAY'][0]['itms'][0]['iamt'], 0.0)
        self.assertEqual({row['sply_ty'] for row in data['nil']['inv']}, {'INTRAB2B', 'INTRB2C', 'INTRAB2C'})
        self.assertEqual(set(data['hsn']), {'hsn_b2b', 'hsn_b2c'})
        docs = {entry['doc_num']: entry['docs'][0] for entry in data['doc_issue']['doc_det']}
        self.assertEqual((docs[1]['totnum'], docs[1]['cancel'], docs[1]['net_issue']), (16, 1, 15))

    def test_files_and_filing(self):
        self.gstr1.action_generate_files()
        data = json.loads(self.gstr1.json_file.content)
        self.assertEqual(data['fp'], '112026')
        self.assertTrue(self.gstr1.xlsx_filename.endswith('.xlsx'))
        self.assertEqual(self.gstr1.xlsx_file.content[:2], b'PK')
        with self.assertRaises(UserError):
            self.gstr1.action_file()
        self.gstr1.write({'arn': 'AA321126123456X', 'filing_date': '2026-12-11'})
        self.gstr1.action_file()
        self.assertEqual(self.gstr1.state, 'filed')
        with self.assertRaises(UserError):
            self.gstr1.action_compute()
        with self.assertRaises(UserError):
            self.gstr1.line_ids[:1].taxable_value = 1.0
        with self.assertRaises(UserError):
            self.gstr1.unlink()
        self.gstr1.action_draft()
        self.gstr1.line_ids[:1].taxable_value = 1.0

    def test_excel_sheets(self):
        self.gstr1.action_generate_files()
        workbook = self.gstr1.xlsx_file.content
        with zipfile.ZipFile(io.BytesIO(workbook)) as archive:
            names = archive.read('xl/workbook.xml').decode()
        for sheet in ('b2b,sez,de', 'b2cl', 'b2cs', 'cdnr', 'cdnur', 'exp', 'at', 'atadj', 'exemp', 'hsn(b2b)',
                      'hsn(b2c)', 'docs'):
            self.assertIn('name="%s"' % sheet, names)

    def test_quarterly_period(self):
        quarter = self.env['om.l10n.in.gstr1'].create({
            'company_id': self.company.id, 'date_from': '2026-10-01', 'period_type': 'quarterly'})
        self.assertEqual(str(quarter.date_to), '2026-12-31')
        quarter.action_compute()
        self.assertEqual(self.amounts(quarter.line_ids.filtered(lambda l: l.section == 'b2cl')),
                         (150000.0, 27000.0, 0.0, 0.0, 0.0))
        self.assertEqual(quarter._om_json_data()['fp'], '122026')
        with self.assertRaises(Exception):
            self.env['om.l10n.in.gstr1'].create({
                'company_id': self.company.id, 'date_from': '2026-11-01', 'period_type': 'quarterly'})

    def test_branch_with_same_gstin(self):
        branch = self.env['res.company'].create({
            'name': 'Kochi Branch', 'parent_id': self.company.id, 'country_id': self.company.country_id.id,
            'state_id': self.company.state_id.id})
        self.env.user.company_ids |= branch
        other = self.env['res.company'].create({
            'name': 'Bengaluru Branch', 'parent_id': self.company.id, 'country_id': self.company.country_id.id,
            'state_id': self.env.ref('base.state_in_ka').id, 'vat': '29AAFCO1234A1Z' + gstin_tools.check_character(
                '29AAFCO1234A1Z')})
        self.env.user.company_ids |= other
        companies, _note = self.gstr1._om_scope()
        self.assertIn(branch, companies)
        self.assertNotIn(other, companies)
