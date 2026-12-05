import datetime
import io
import json

import openpyxl

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.l10n_in.tests.common import L10nInTestInvoicingCommon
from odoo.addons.om_l10n_in_gstr2b.models import gstr2b_file

COMPANY_GSTIN = '24AAGCC7144L6ZE'
INTRA = '24ABCPM8965E1ZE'   # partner_a, Gujarat
INTER = '27DJMPM8965E1ZE'   # partner_b, Maharashtra


def b2b_doc(number, date, taxable, igst=0.0, cgst=0.0, sgst=0.0, **extra):
    return {'inum': number, 'typ': 'R', 'dt': date, 'val': taxable + igst + cgst + sgst, 'pos': '24', 'rev': 'N',
            'itcavl': 'Y', 'rsn': '', 'diffprcnt': 1, 'srctyp': '', 'txval': taxable, 'igst': igst, 'cgst': cgst,
            'sgst': sgst, 'cess': 0, **extra}


def statement(period, sections, gstin=COMPANY_GSTIN, wrap=True):
    data = {'gstin': gstin, 'rtnprd': period, 'version': '1.0', 'gendt': '14-%s-%s' % (period[:2], period[2:]),
            'docdata': sections}
    return json.dumps({'chksum': 'x', 'data': data} if wrap else data).encode()


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGstr2b(L10nInTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.default_company
        CT = cls.env['account.chart.template'].with_company(cls.company)
        cls.gst5 = CT.ref('sgst_purchase_5')           # CGST 2.5 % + SGST 2.5 %
        cls.igst18 = CT.ref('igst_purchase_18')
        cls.igst18_rc = CT.ref('igst_purchase_18_rc')
        cls.Recon = cls.env['om.l10n.in.gstr2b']

    def bill(self, partner, ref, date, price, taxes, move_type='in_invoice'):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'ref': ref, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({
                'name': 'Goods', 'quantity': 1, 'price_unit': price, 'tax_ids': [Command.set(taxes.ids)],
                'account_id': self.company_data['default_account_expense'].id,
            })],
        })
        move.action_post()
        return move

    def recon(self, month, year=2026, **values):
        return self.Recon.create({'company_id': self.company.id, 'month': '%02d' % month, 'year': year,
                                  'gstin': COMPANY_GSTIN, **values})

    def load(self, rec, raw, filename='2b.json'):
        rec._om_import(gstr2b_file.parse(raw, filename), filename)

    def line_of(self, rec, number):
        return rec.line_ids.filtered(lambda l: l.document_number == number or (
            l.source == 'books' and l.bill_number == number))

    # ------------------------------------------------------------------
    # File layouts
    # ------------------------------------------------------------------

    def test_parse_json_sections(self):
        raw = statement('112026', {
            'b2b': [{'ctin': INTRA, 'trdnm': 'Intra Traders', 'supfildt': '11-12-2026', 'supprd': '112026',
                     'inv': [b2b_doc('INV/0042', '05-11-2026', 1000, cgst=25, sgst=25, irn='abc')]}],
            'b2ba': [{'ctin': INTER, 'trdnm': 'Inter', 'supprd': '112026',
                      'inv': [b2b_doc('A-7', '02-10-2026', 500, igst=90, oinum='7', oidt='01-10-2026')]}],
            'cdnr': [{'ctin': INTRA, 'trdnm': 'Intra Traders', 'supprd': '112026',
                      'nt': [{'ntnum': 'CN-1', 'typ': 'C', 'suptyp': 'R', 'dt': '20-11-2026', 'val': 105,
                              'pos': '24', 'rev': 'N', 'itcavl': 'N', 'rsn': 'C', 'txval': 100, 'cgst': 2.5,
                              'sgst': 2.5, 'igst': 0, 'cess': 0},
                             {'ntnum': 'DN-1', 'typ': 'D', 'dt': '21-11-2026', 'rev': 'Y',
                              'items': [{'txval': 200, 'igst': 36}, {'txval': 100, 'igst': 18}]}]}],
            'cdnra': [{'ctin': INTRA, 'nt': [{'ntnum': 'CN-2', 'typ': 'C', 'dt': '22-11-2026', 'ontnum': 'CN-0',
                                              'ontdt': '01-09-2026', 'txval': 10, 'cgst': 0.25, 'sgst': 0.25}]}],
            'isd': [{'ctin': '24AAACI1234A1ZB', 'trdnm': 'Head office', 'supprd': '112026',
                     'doclist': [{'doctyp': 'C', 'docnum': 'ISD-9', 'docdt': '30-11-2026', 'itcelg': 'N',
                                  'igst': 40, 'cgst': 0, 'sgst': 0, 'cess': 0}]}],
            'impg': [{'refdt': '10-11-2026', 'portcd': 'INNSA1', 'boenum': '1234567', 'boedt': '09-11-2026',
                      'isamd': 'N', 'txval': 10000, 'igst': 1800, 'cess': 0}],
            'impgsez': [{'ctin': '24AAACS1234A1Z1', 'trdnm': 'SEZ Unit',
                         'boe': [{'portcd': 'INAMD4', 'boenum': '7654321', 'boedt': '12-11-2026', 'txval': 50,
                                  'igst': 9}]}],
        })
        parsed = gstr2b_file.parse(raw)
        self.assertEqual((parsed['gstin'], parsed['period']), (COMPANY_GSTIN, '112026'))
        self.assertEqual(parsed['generated'], datetime.date(2026, 11, 14))
        docs = {doc['number']: doc for doc in parsed['documents']}
        self.assertEqual(len(parsed['documents']), 8)
        inv = docs['INV/0042']
        self.assertEqual((inv['section'], inv['doc_type'], inv['supplier_gstin'], inv['date']),
                         ('b2b', 'invoice', INTRA, datetime.date(2026, 11, 5)))
        self.assertEqual((inv['taxable_value'], inv['cgst'], inv['sgst'], inv['invoice_value']), (1000, 25, 25, 1050))
        self.assertEqual((inv['supplier_period'], inv['supplier_filing_date'], inv['irn']),
                         ('112026', datetime.date(2026, 12, 11), 'abc'))
        self.assertEqual((docs['A-7']['original_number'], docs['A-7']['original_date'], docs['A-7']['amended']),
                         ('7', datetime.date(2026, 10, 1), True))
        self.assertEqual((docs['CN-1']['doc_type'], docs['CN-1']['itc_available'], docs['CN-1']['itc_reason']),
                         ('credit', False, 'C'))
        # totals per rate added up when the document has none, reverse charge flag
        self.assertEqual((docs['DN-1']['doc_type'], docs['DN-1']['taxable_value'], docs['DN-1']['igst'],
                          docs['DN-1']['reverse_charge']), ('debit', 300, 54, True))
        self.assertEqual((docs['CN-2']['section'], docs['CN-2']['original_number']), ('cdnra', 'CN-0'))
        self.assertEqual((docs['ISD-9']['doc_type'], docs['ISD-9']['itc_available'], docs['ISD-9']['igst']),
                         ('credit', False, 40))
        self.assertEqual((docs['1234567']['section'], docs['1234567']['doc_type'], docs['1234567']['port_code'],
                          docs['1234567']['supplier_gstin'], docs['1234567']['date']),
                         ('impg', 'boe', 'INNSA1', '', datetime.date(2026, 11, 9)))
        self.assertEqual((docs['7654321']['section'], docs['7654321']['supplier_gstin']),
                         ('impgsez', '24AAACS1234A1Z1'))
        # the same file without the outer "data" envelope
        unwrapped = statement('112026', {'b2b': [{'ctin': INTRA, 'inv': [b2b_doc('X1', '01-11-2026', 1)]}]},
                              wrap=False)
        self.assertEqual(len(gstr2b_file.parse(unwrapped)['documents']), 1)
        with self.assertRaises(gstr2b_file.Gstr2bFileError):
            gstr2b_file.parse(b'{"foo": 1}')

    def test_parse_excel(self):
        book = openpyxl.Workbook()
        readme = book.active
        readme.title = 'Read me'
        readme.append(['Goods and Services Tax - GSTR-2B'])
        readme.append(['GSTIN', COMPANY_GSTIN])
        readme.append(['Tax Period', 'November'])
        b2b = book.create_sheet('B2B')
        b2b.append(['Taxable inward supplies received from registered persons'])
        b2b.append(['GSTIN of supplier', 'Trade/Legal name', 'Invoice Details', None, None, None,
                    'Place of supply', 'Supply Attract Reverse Charge', 'Taxable Value (₹)', 'Tax Amount',
                    None, None, None, 'GSTR-1/IFF/GSTR-5 Period', 'GSTR-1/IFF/GSTR-5 Filing Date',
                    'ITC Availability', 'Reason', 'Applicable % of Tax Rate', 'Source', 'IRN', 'IRN Date'])
        b2b.append([None, None, 'Invoice number', 'Invoice type', 'Invoice Date', 'Invoice Value(₹)', None, None,
                    None, 'Integrated Tax(₹)', 'Central Tax(₹)', 'State/UT Tax(₹)', 'Cess(₹)', None,
                    None, None, None, None, None, None, None])
        b2b.append([INTRA, 'Intra Traders', 'INV/0042', 'Regular', '05/11/2026', 1050, '24-Gujarat', 'No', 1000,
                    0, 25, 25, 0, "Nov'26", '11/12/2026', 'Yes', '', 100, 'e-Invoice', 'irn1', '05/11/2026'])
        b2b.append([INTER, 'Inter', 'S-9', 'Regular', datetime.datetime(2026, 11, 8), 1180, '24-Gujarat', 'Yes',
                    1000, 180, 0, 0, 0, "Nov'26", '12/12/2026', 'No', 'POS', None, None, None, None])
        b2b.append([None] * 5)
        cdnr = book.create_sheet('B2B-CDNR')
        cdnr.append(['GSTIN of supplier', 'Trade/Legal name', 'Credit note/Debit note details', None, None, None,
                     None, 'Place of supply', 'Supply Attract Reverse Charge', 'Taxable Value (₹)',
                     'Tax Amount', None, None, None, 'ITC Availability'])
        cdnr.append([None, None, 'Note number', 'Note type', 'Note Supply type', 'Note date', 'Note Value (₹)',
                     None, None, None, 'Integrated Tax(₹)', 'Central Tax(₹)', 'State/UT Tax(₹)',
                     'Cess(₹)', None])
        cdnr.append([INTRA, 'Intra Traders', 'CN-1', 'Credit Note', 'Regular', '20-11-2026', 105, '24-Gujarat',
                     'No', 100, 0, 2.5, 2.5, 0, 'Yes'])
        impg = book.create_sheet('IMPG')
        impg.append(['Icegate Reference Date', 'Bill of Entry Details', None, None, None, 'Amount of tax (₹)',
                     None, 'Amended (Yes)'])
        impg.append([None, 'Port Code', 'Number', 'Date', 'Taxable Value', 'Integrated Tax(₹)', 'Cess(₹)',
                     None])
        impg.append(['10/11/2026', 'INNSA1', 1234567, '09/11/2026', 10000, 1800, 0, 'No'])
        out = io.BytesIO()
        book.save(out)
        parsed = gstr2b_file.parse(out.getvalue(), '2b.xlsx')
        self.assertEqual(parsed['gstin'], COMPANY_GSTIN)
        docs = {doc['number']: doc for doc in parsed['documents']}
        self.assertEqual(sorted(docs), ['1234567', 'CN-1', 'INV/0042', 'S-9'])
        inv = docs['INV/0042']
        self.assertEqual((inv['supplier_gstin'], inv['date'], inv['taxable_value'], inv['cgst'], inv['sgst'],
                          inv['invoice_value'], inv['pos'], inv['irn'], inv['irn_date'], inv['rate_percent']),
                         (INTRA, datetime.date(2026, 11, 5), 1000, 25, 25, 1050, '24', 'irn1',
                          datetime.date(2026, 11, 5), 100))
        self.assertEqual(inv['supplier_filing_date'], datetime.date(2026, 12, 11))
        s9 = docs['S-9']
        self.assertEqual((s9['date'], s9['igst'], s9['reverse_charge'], s9['itc_available'], s9['itc_reason']),
                         (datetime.date(2026, 11, 8), 180, True, False, 'POS'))
        cn = docs['CN-1']
        self.assertEqual((cn['section'], cn['doc_type'], cn['date'], cn['taxable_value'], cn['cgst']),
                         ('cdnr', 'credit', datetime.date(2026, 11, 20), 100, 2.5))
        boe = docs['1234567']
        self.assertEqual((boe['section'], boe['port_code'], boe['date'], boe['taxable_value'], boe['igst']),
                         ('impg', 'INNSA1', datetime.date(2026, 11, 9), 10000, 1800))

    def test_number_normalisation(self):
        norm = gstr2b_file.normalize_number
        self.assertEqual(norm('INV/2026/0042'), norm('inv-2026-42'))
        self.assertEqual(norm(' 00042 '), '42')
        self.assertNotEqual(norm('INV/42'), norm('INV/43'))
        self.assertGreaterEqual(gstr2b_file.number_similarity('INV42', 'INV-42/26-27'), 0.75)
        self.assertLess(gstr2b_file.number_similarity('INV42', 'PO-99881'), 0.75)

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------

    def test_match_and_tolerance(self):
        bill = self.bill(self.partner_a, 'INV/0042', '2026-11-05', 1000, self.gst5)
        rec = self.recon(11)
        doc = b2b_doc('inv-42', '05-11-2026', 1000.80, cgst=25, sgst=25)
        self.load(rec, statement('112026', {'b2b': [{'ctin': INTRA, 'inv': [doc]}]}))
        line = self.line_of(rec, 'inv-42')
        self.assertEqual(line.move_id, bill)
        self.assertEqual((line.status, line.bill_taxable_value, line.bill_cgst, line.bill_sgst),
                         ('matched', 1000, 25, 25), "0.80 is within the default tolerance of 1.00")
        # a difference above the tolerance: partly matched with the difference named
        doc['txval'] = 1002
        self.load(rec, statement('112026', {'b2b': [{'ctin': INTRA, 'inv': [doc]}]}))
        line = self.line_of(rec, 'inv-42')
        self.assertEqual((line.move_id, line.status), (bill, 'partial'))
        self.assertIn('taxable value', line.difference)
        rec.amount_tolerance = 5
        rec.action_reconcile()
        self.assertEqual(line.status, 'matched')
        # date out of the tolerance in days
        doc['dt'] = '07-11-2026'
        self.load(rec, statement('112026', {'b2b': [{'ctin': INTRA, 'inv': [doc]}]}))
        line = self.line_of(rec, 'inv-42')
        self.assertEqual(line.status, 'partial')
        self.assertIn('date', line.difference)
        rec.date_tolerance = 2
        rec.action_reconcile()
        self.assertEqual(line.status, 'matched')
        # the GSTIN is part of the key: the same number from another supplier is not this bill
        other = b2b_doc('INV/0042', '05-11-2026', 1000, igst=180)
        self.load(rec, statement('112026', {'b2b': [{'ctin': INTER, 'inv': [other]}]}))
        self.assertFalse(self.line_of(rec, 'INV/0042').filtered(lambda l: l.source == '2b').move_id)

    def test_statuses(self):
        matched = self.bill(self.partner_b, 'B-1', '2026-11-02', 1000, self.igst18)
        missing_2b = self.bill(self.partner_b, 'B-2', '2026-11-03', 500, self.igst18)
        refund = self.bill(self.partner_a, 'CN-7', '2026-11-04', 100, self.gst5, move_type='in_refund')
        rc_bill = self.bill(self.partner_b, 'RC-1', '2026-11-06', 1000, self.igst18_rc)
        rec = self.recon(11)
        self.load(rec, statement('112026', {
            'b2b': [{'ctin': INTER, 'inv': [
                b2b_doc('B-1', '02-11-2026', 1000, igst=180),
                b2b_doc('B-9', '09-11-2026', 300, igst=54),
                b2b_doc('NA-1', '10-11-2026', 200, igst=36, itcavl='N', rsn='P'),
                b2b_doc('RC-1', '06-11-2026', 1000, igst=180, rev='Y'),
            ]}],
            'cdnr': [{'ctin': INTRA, 'nt': [{'ntnum': 'CN-7', 'typ': 'C', 'dt': '04-11-2026', 'txval': 100,
                                             'cgst': 2.5, 'sgst': 2.5, 'igst': 0, 'cess': 0, 'rev': 'N',
                                             'itcavl': 'Y'}]}],
        }))
        status = {(line.document_number or line.bill_number): line.status for line in rec.line_ids}
        self.assertEqual(status, {'B-1': 'matched', 'B-9': 'missing_books', 'NA-1': 'itc_na',
                                  'RC-1': 'reverse_charge', 'CN-7': 'matched', 'B-2': 'missing_2b'})
        self.assertEqual(self.line_of(rec, 'B-1').move_id, matched)
        self.assertEqual(self.line_of(rec, 'CN-7').filtered(lambda l: l.source == '2b').move_id, refund)
        rc_line = self.line_of(rec, 'RC-1').filtered(lambda l: l.source == '2b')
        self.assertEqual((rc_line.move_id, rc_line.match_status, rc_line.bill_igst), (rc_bill, 'matched', 180),
                         "the reverse charge tax counts once, on its credit side")
        self.assertEqual(self.line_of(rec, 'B-2').move_id, missing_2b)
        self.assertEqual((rec.count_matched, rec.count_missing_books, rec.count_missing_2b, rec.count_itc_na,
                          rec.count_reverse_charge), (2, 1, 1, 1, 1))
        self.assertEqual(rec.tax_matched, 185)
        self.assertEqual(rec.tax_missing_2b, 90)

    def test_suggestion_and_manual_match(self):
        bill = self.bill(self.partner_b, 'INV-42/26-27', '2026-11-05', 1000, self.igst18)
        rec = self.recon(11)
        self.load(rec, statement('112026', {'b2b': [{'ctin': INTER, 'inv': [
            b2b_doc('INV42', '05-11-2026', 1000, igst=180)]}]}))
        line = self.line_of(rec, 'INV42')
        self.assertFalse(line.move_id, "a close number is suggested, never matched on its own")
        self.assertEqual(line.status, 'missing_books')
        self.assertEqual(line.suggested_move_ids, bill)
        wizard = self.env['om.l10n.in.gstr2b.match'].create({'line_id': line.id})
        self.assertEqual(wizard.move_id, bill, "the best suggestion is proposed")
        wizard.action_match()
        self.assertEqual((line.move_id, line.match_mode, line.status), (bill, 'manual', 'partial'))
        self.assertIn('number', line.difference)
        self.assertFalse(rec.line_ids.filtered(lambda l: l.source == 'books'), "the bill is no more missing in 2B")
        rec.action_reconcile()
        self.assertEqual(line.move_id, bill, "a manual match is kept when reconciling again")
        line.action_unmatch()
        self.assertEqual((line.move_id, line.match_mode, line.status), (bill.browse(), 'unmatched', 'missing_books'))
        self.assertEqual(rec.line_ids.filtered(lambda l: l.source == 'books').move_id, bill)
        rec.action_reconcile()
        self.assertFalse(line.move_id, "a document unmatched by hand stays unmatched")

    def test_carry_forward_and_claim_period(self):
        october = self.bill(self.partner_b, 'OCT-1', '2026-10-20', 1000, self.igst18)
        late = self.bill(self.partner_b, 'OCT-2', '2026-10-25', 2000, self.igst18)
        rec_oct = self.recon(10)
        self.load(rec_oct, statement('102026', {'b2b': [{'ctin': INTER, 'inv': [
            b2b_doc('OCT-1', '20-10-2026', 1000, igst=180)]}]}))
        self.assertEqual(self.line_of(rec_oct, 'OCT-2').status, 'missing_2b')
        self.assertFalse(self.line_of(rec_oct, 'OCT-2').carried_forward)
        rec_oct.action_done()
        self.assertEqual(october.om_itc_claim_date, datetime.date(2026, 10, 1))
        self.assertFalse(late.om_itc_claim_date)
        # November: the October bill still missing is carried forward, the claimed one is not looked for again
        november = self.bill(self.partner_b, 'NOV-1', '2026-11-03', 500, self.igst18)
        rec_nov = self.recon(11)
        self.load(rec_nov, statement('112026', {'b2b': [{'ctin': INTER, 'inv': []}]}))
        books = rec_nov.line_ids.filtered(lambda l: l.source == 'books')
        self.assertEqual(books.move_id, late | november)
        self.assertTrue(self.line_of(rec_nov, 'OCT-2').carried_forward)
        self.assertFalse(self.line_of(rec_nov, 'NOV-1').carried_forward)
        self.assertEqual((rec_nov.count_carried, rec_nov.tax_carried), (1, 360))
        # the supplier files it late: it is in the November GSTR-2B and claimed in November
        self.load(rec_nov, statement('112026', {'b2b': [{'ctin': INTER, 'inv': [
            b2b_doc('OCT-2', '25-10-2026', 2000, igst=360), b2b_doc('NOV-1', '03-11-2026', 500, igst=90)]}]}))
        self.assertEqual(self.line_of(rec_nov, 'OCT-2').filtered(lambda l: l.source == '2b').move_id, late)
        self.assertFalse(rec_nov.line_ids.filtered(lambda l: l.source == 'books'))
        self.line_of(rec_nov, 'NOV-1').ims_action = 'rejected'
        rec_nov.action_done()
        self.assertEqual(late.om_itc_claim_date, datetime.date(2026, 11, 1))
        self.assertFalse(november.om_itc_claim_date, "a document rejected in the IMS is not claimed")
        self.assertEqual(october.om_itc_claim_date, datetime.date(2026, 10, 1))
        rec_nov.action_draft()
        self.assertFalse(late.om_itc_claim_date)
        self.assertEqual(october.om_itc_claim_date, datetime.date(2026, 10, 1),
                         "resetting a period clears only the claims it made")
        # a bill matched in October is never matched again in November
        self.load(rec_nov, statement('112026', {'b2b': [{'ctin': INTER, 'inv': [
            b2b_doc('OCT-1', '20-10-2026', 1000, igst=180)]}]}))
        self.assertFalse(self.line_of(rec_nov, 'OCT-1').move_id)

    # ------------------------------------------------------------------
    # IMS
    # ------------------------------------------------------------------

    def test_ims_actions_and_export(self):
        self.bill(self.partner_b, 'B-1', '2026-11-02', 1000, self.igst18)
        rec = self.recon(11)
        raw = statement('112026', {
            'b2b': [{'ctin': INTER, 'supprd': '112026', 'inv': [
                b2b_doc('B-1', '02-11-2026', 1000, igst=180), b2b_doc('B-9', '09-11-2026', 300, igst=54),
                b2b_doc('RC-1', '06-11-2026', 100, igst=18, rev='Y')]}],
            'cdnr': [{'ctin': INTER, 'nt': [{'ntnum': 'CN-1', 'typ': 'C', 'dt': '10-11-2026', 'txval': 10,
                                             'igst': 1.8, 'val': 11.8, 'pos': '24'}]}],
            'impg': [{'boenum': '1234567', 'boedt': '09-11-2026', 'txval': 10000, 'igst': 1800}],
        })
        self.load(rec, raw)
        self.assertFalse(self.line_of(rec, 'RC-1').ims_applicable)
        self.assertFalse(self.line_of(rec, '1234567').ims_applicable)
        with self.assertRaises(UserError):
            self.line_of(rec, '1234567').ims_action = 'accepted'
        rec.action_propose_ims()
        actions = {line.document_number: line.ims_action for line in rec.line_ids if line.source == '2b'}
        self.assertEqual(actions, {'B-1': 'accepted', 'B-9': 'pending', 'CN-1': 'pending', 'RC-1': 'no_action',
                                   '1234567': 'no_action'})
        self.line_of(rec, 'B-9').action_ims_reject()
        # a new import of the same statement keeps the actions
        self.load(rec, raw)
        self.assertEqual(self.line_of(rec, 'B-9').ims_action, 'rejected')
        rec.action_export_ims_json()
        self.assertEqual(rec.ims_filename, 'IMS_%s_112026.json' % COMPANY_GSTIN)
        payload = json.loads(rec.ims_file.content)
        self.assertEqual((payload['rtin'], payload['rtnprd']), (COMPANY_GSTIN, '112026'))
        b2b = {row['inum']: row for row in payload['invdata']['b2b']}
        self.assertEqual({k: v['action'] for k, v in b2b.items()}, {'B-1': 'A', 'B-9': 'R'})
        self.assertEqual((b2b['B-1']['stin'], b2b['B-1']['idt'], b2b['B-1']['iamt'], b2b['B-1']['rtnprd']),
                         (INTER, '02-11-2026', 180, '112026'))
        cdn = payload['invdata']['cdn'][0]
        self.assertEqual((cdn['nt_num'], cdn['ntty'], cdn['action']), ('CN-1', 'C', 'P'))
        rec.action_export_ims_xlsx()
        sheet = openpyxl.load_workbook(io.BytesIO(rec.ims_file.content)).active
        rows = list(sheet.iter_rows(values_only=True))
        self.assertEqual(rows[0][4], 'Document Number')
        self.assertEqual(sorted((row[4], row[-1]) for row in rows[1:]), [('B-1', 'A'), ('B-9', 'R'), ('CN-1', 'P')])
        rec.action_done()
        with self.assertRaises(UserError):
            self.line_of(rec, 'B-1').ims_action = 'pending'

    # ------------------------------------------------------------------
    # Checks and follow-up
    # ------------------------------------------------------------------

    def test_import_checks(self):
        rec = self.recon(11)
        with self.assertRaises(UserError):
            self.load(rec, statement('112026', {'b2b': []}, gstin='27DJMPM8965E1ZE'))
        with self.assertRaises(UserError):
            self.load(rec, statement('102026', {'b2b': []}))
        wizard = self.env['om.l10n.in.gstr2b.import'].create({
            'reconciliation_id': rec.id, 'data_file': BinaryBytes(b'not a file'), 'filename': 'x.json'})
        with self.assertRaises(UserError):
            wizard.action_import()

    def test_vendor_followup(self):
        self.bill(self.partner_b, 'B-2', '2026-11-03', 500, self.igst18)
        self.partner_b.email = 'vendor@example.com'
        rec = self.recon(11)
        self.load(rec, statement('112026', {'b2b': [{'ctin': INTER, 'inv': []}]}))
        self.assertEqual(rec.vendor_count, 1)
        vendor = rec.vendor_ids
        self.assertEqual((vendor.partner_id, vendor.missing_count, vendor.missing_tax), (self.partner_b, 1, 90))
        template = self.env.ref('om_l10n_in_gstr2b.mail_template_gstr2b_vendor')
        body = template._render_field('body_html', vendor.ids)[vendor.id]
        self.assertIn('B-2', body)
        composer = self.env['mail.compose.message'].with_context(vendor.action_send_mail()['context']).create({})
        composer._action_send_mail()
        self.assertTrue(vendor.last_sent)
