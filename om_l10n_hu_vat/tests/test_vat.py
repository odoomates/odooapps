from datetime import date

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_hu_vat.models import form65
from odoo.addons.om_l10n_hu_vat.models.hu_calendar import next_working_day


class HuVatCase(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.vat = '12345676-2-41'
        hungary = cls.env.ref('base.hu')
        cls.customer = cls.env['res.partner'].create({'name': 'Vevo Kft.', 'country_id': hungary.id})
        cls.supplier = cls.env['res.partner'].create({
            'name': 'Szallito Kft.', 'vat': '10773381-2-44', 'country_id': hungary.id})

    @classmethod
    def tax(cls, name):
        tax = cls.env['account.chart.template'].with_company(cls.company).ref(name)
        tax.active = True
        return tax

    @classmethod
    def move(cls, move_type, day, price, tax_name, partner=None, **values):
        purchase = move_type in ('in_invoice', 'in_refund')
        move = cls.env['account.move'].create({
            'move_type': move_type, 'partner_id': (partner or (cls.supplier if purchase else cls.customer)).id,
            'invoice_date': day, 'date': day, 'ref': 'SZ-%s-%s' % (day, price) if purchase else False, **values,
            'invoice_line_ids': [Command.create({
                'name': tax_name, 'quantity': 1, 'price_unit': price, 'tax_ids': [Command.set(cls.tax(tax_name).ids)],
            })],
        })
        move.action_post()
        return move

    def new_return(self, day=date(2026, 4, 1), period='monthly', **values):
        record = self.env['om.l10n.hu.vat'].create({
            'company_id': self.company.id, 'period_type': period, 'date_from': day, **values})
        record.action_compute()
        return record

    def figures(self, record):
        """{line: (a, b, c)} of the lines of the books with a figure."""
        return {line.box: (line.adjustment, line.base, line.tax) for line in record.line_ids
                if line.is_input and (line.adjustment or line.base or line.tax)}


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuVat(HuVatCase):

    def test_lines_of_the_form(self):
        day = date(2026, 4, 10)
        for price, tax in ((1000400.0, 'F27'), (200000.0, 'F18'), (100000.0, 'F5S'), (300000.0, 'FEUT'),
                           (400000.0, 'FEUSZ'), (500000.0, 'FEXT'), (600000.0, 'FEXS'), (700000.0, 'FT'),
                           (800000.0, 'FA'), (90000.0, 'FEUTG')):
            self.move('out_invoice', day, price, tax)
        self.move('out_refund', day, 100000.0, 'F27')
        for price, tax in ((100000.0, 'V27'), (200000.0, 'V27TE'), (50000.0, 'V5'), (10000.0, 'VF'),
                           (20000.0, 'VEU27T'), (30000.0, 'VEU27S'), (40000.0, 'VIMS'), (60000.0, 'VKOMP12')):
            self.move('in_invoice', day, price, tax)
        record = self.new_return()
        self.assertEqual(self.figures(record), {
            '01': (0, 500, 0), '37': (0, 500, 0), '02': (0, 300, 0), '89': (0, 90, 0), '91': (0, 1000, 0),
            '92': (0, 400, 0), '08': (0, 700, 0), '05': (0, 100, 5), '06': (0, 200, 36),
            '07': (0, 900, 243),                  # 1,000,400 - 100,000; 270,108 - 27,000
            '29': (0, 10, 3), '14': (0, 20, 5), '18': (0, 30, 8), '26': (0, 40, 11),
            '64': (0, 50, 3), '66': (3, 310, 84),  # 27,000 + 54,000 + 2,700, of which 2,700 reverse charge
            '77': (0, 200, 54), '69': (0, 20, 5), '67': (0, 30, 8), '71': (0, 40, 11), '73': (0, 60, 7),
        })
        lines = {line.box: line for line in record.line_ids}
        self.assertEqual((lines['36'].base, lines['36'].tax), (2800, 311))
        self.assertEqual((lines['76'].base, lines['76'].tax), (510, 118))
        self.assertEqual((lines['83'].tax, lines['84'].tax, lines['85'].tax, lines['86'].tax), (193, 193, 0, 0))
        self.assertEqual(record.amount_payable, 193000)
        self.assertFalse(record.check_ids.filtered(lambda check: check.code == 'tax_line'))
        self.assertIn('SZ-', lines['66'].action_open_items() and record.invoice_ids[0].number)

    def test_every_tax_of_the_localization_has_a_place(self):
        taxes = self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', '=', self.company.id), ('type_tax_use', 'in', ('sale', 'purchase'))]).filtered(
                lambda tax: tax.get_external_id()[tax.id].startswith('account.%s_' % self.company.id))
        self.assertGreater(len(taxes), 40)
        for tax in taxes:
            lines = form65.sale_lines if tax.type_tax_use == 'sale' else form65.purchase_lines
            self.assertTrue(tax.om_hu_vat_kind_used, tax.name)
            self.assertIsNotNone(lines(tax.om_hu_vat_kind_used, int(tax.amount)), tax.name)

    def test_carry_forward_and_refund(self):
        self.move('in_invoice', date(2026, 4, 10), 3000000.0, 'V27')
        april = self.new_return()
        self.assertEqual((april.amount_refund, april.amount_carried), (0, 810000))
        april.refund_requested = True
        self.assertEqual(april.amount_carried, 810000, "below the limit of 1,000,000 HUF")
        self.assertIn('refund', april._om_check_values() and [c['code'] for c in april._om_check_values()])
        self.move('in_invoice', date(2026, 5, 10), 1000000.0, 'V27')
        may = self.new_return(date(2026, 5, 1), refund_requested=True)
        lines = {line.box: line.tax for line in may.line_ids}
        self.assertEqual(lines['82'], 810)
        self.assertEqual((may.amount_refund, may.amount_carried), (1080000, 0))

    def test_vendor_credit_note(self):
        bill = self.move('in_invoice', date(2026, 3, 10), 100000.0, 'V27')
        self.move('in_invoice', date(2026, 4, 5), 200000.0, 'V27')
        self.move('in_refund', date(2026, 4, 10), 40000.0, 'V27', reversed_entry_id=bill.id)
        record = self.new_return()
        self.assertEqual(self.figures(record), {'31': (11, 40, 11), '66': (0, 200, 54)})
        rows = [(row.sheet, row.row_type, row.move_id.move_type, row.base, row.tax) for row in record.invoice_ids]
        self.assertEqual(sorted(rows, key=str), [
            ('02', False, 'in_invoice', 200000, 54000), ('02K', 'E', 'in_invoice', 100000, 27000),
            ('02K', 'KT', 'in_refund', -40000, -10800)])
        lines = {line.box: line for line in record.line_ids}
        self.assertEqual((lines['105'].tax, lines['106'].tax, lines['108'].tax), (54, -11, 43))
        self.assertEqual((lines['109'].tax, lines['109'].adjustment), (43, 0))

    def test_partial_deduction(self):
        tax = self.tax('V27').copy({'name': 'V27 50%'})
        tax.write({'repartition_line_ids': [
            command for document_type in ('invoice', 'refund') for command in (
                Command.update(tax.repartition_line_ids.filtered(
                    lambda line: line.repartition_type == 'tax' and line.document_type == document_type).id,
                    {'factor_percent': 50}),
                Command.create({'document_type': document_type, 'repartition_type': 'tax', 'factor_percent': 50,
                                'use_in_tax_closing': False}))]})
        move = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.supplier.id, 'invoice_date': date(2026, 4, 2),
            'date': date(2026, 4, 2), 'ref': 'TEL-1', 'invoice_line_ids': [Command.create({
                'name': 'Phone', 'price_unit': 100000.0, 'tax_ids': [Command.set(tax.ids)]})]})
        move.action_post()
        record = self.new_return()
        self.assertEqual(self.figures(record), {'66': (0, 50, 14)})
        self.assertEqual((record.invoice_ids.base, record.invoice_ids.tax, record.invoice_ids.deducted_27),
                         (100000, 27000, 13500))

    def test_manual_figures_and_adjustments(self):
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'F27')
        record = self.new_return()
        lines = {line.box: line for line in record.line_ids}
        lines['10'].write({'base': 50, 'tax': 14})
        record.adjustment_ids = [Command.create({'line_id': lines['07'].id, 'reason': 'other', 'base': 10, 'tax': 3})]
        self.assertEqual((lines['07'].tax, lines['36'].tax, lines['84'].tax), (30, 44, 44))
        record.action_compute()
        self.assertEqual((lines['10'].tax, lines['36'].tax), (14, 44))

    def test_self_revision(self):
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'F27')
        first = self.new_return()
        self.move('out_invoice', date(2026, 4, 11), 50000.0, 'F27')
        with self.assertRaises(ValidationError):
            self.new_return()
        with self.assertRaises(ValidationError):
            self.new_return(nature='O')
        revision = self.new_return(nature='O', origin_id=first.id)
        self.assertEqual((first.amount_payable, revision.amount_payable), (27000, 41000))
        self.assertEqual((revision.revision_increase, revision.revision_decrease), (14000, 0))

    def test_due_dates_and_rounding(self):
        self.assertEqual(self.new_return(date(2026, 4, 1)).date_due, date(2026, 5, 20))
        # 20 August is a public holiday, 2026-08-21 a Friday
        self.assertEqual(self.new_return(date(2026, 7, 1)).date_due, date(2026, 8, 21))
        self.assertEqual(self.new_return(date(2025, 1, 1), 'yearly').date_due, date(2026, 2, 25))
        self.assertEqual(next_working_day(date(2027, 3, 26)), date(2027, 3, 30), "Good Friday to Easter Monday")
        self.assertEqual([form65.thousands(value) for value in (499.0, 500.0, 499.5, -499.0, -500.0, 1499.0)],
                         [0, 1, 1, 0, -1, 1])

    def test_missing_supplier_number_and_frequency(self):
        partner = self.env['res.partner'].create({'name': 'Szam nelkul', 'country_id': self.env.ref('base.hu').id})
        self.move('in_invoice', date(2026, 4, 10), 10000.0, 'V27', partner)
        self.move('out_invoice', date(2026, 4, 10), 5000000.0, 'F27')
        record = self.new_return(period='quarterly')
        codes = record.check_ids.mapped('code')
        self.assertIn('partner_number', codes)
        self.assertIn('monthly', codes)
        # 1,350,000 - 2,700
        self.assertIn('1 347 300', record.check_ids.filtered(lambda c: c.code == 'monthly').message)

    def test_excel_and_pdf(self):
        self.move('in_invoice', date(2026, 4, 10), 100000.0, 'V27')
        record = self.new_return()
        record.action_export_xlsx()
        self.assertTrue(record.xlsx_file)
        html = self.env['ir.actions.report']._render_qweb_html('om_l10n_hu_vat.report_vat', record.ids)[0].decode()
        self.assertIn('10773381', html)
