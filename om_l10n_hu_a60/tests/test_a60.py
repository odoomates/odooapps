from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.om_l10n_hu_vat.tests.test_vat import HuVatCase


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuA60(HuVatCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slovak = cls.env['res.partner'].create({
            'name': 'Odberatel s.r.o.', 'vat': 'SK2020317068', 'country_id': cls.env.ref('base.sk').id})
        cls.greek = cls.env['res.partner'].create({
            'name': 'Pelatis AE', 'vat': 'EL094259216', 'country_id': cls.env.ref('base.gr').id})
        cls.unknown = [cls.env['res.partner'].create({'name': name, 'country_id': cls.env.ref('base.at').id})
                       for name in ('Dienst Eins', 'Dienst Zwei')]

    def new_statement(self, day=date(2026, 4, 1), period='monthly', **values):
        record = self.env['om.l10n.hu.a60'].create({
            'company_id': self.company.id, 'period_type': period, 'date_from': day, **values})
        record.action_compute()
        return record

    def lines(self, record):
        return {(line.sheet, line.mark or '', line.country_code + (line.vat_number or '')): line.base
                for line in record.line_ids}

    def test_lines_per_partner_and_kind(self):
        day = date(2026, 4, 10)
        self.move('out_invoice', day, 1000600.0, 'FEUT', self.slovak)
        self.move('out_refund', day, 200000.0, 'FEUT', self.slovak)
        self.move('out_invoice', day, 300000.0, 'FEUTG', self.slovak)
        self.move('out_invoice', day, 400000.0, 'FEUTR', self.greek)
        self.move('out_invoice', day, 500000.0, 'FEUSZ', self.greek)
        self.move('out_invoice', day, 900000.0, 'F27')
        self.move('in_invoice', day, 100000.0, 'VEU27T', self.slovak)
        self.move('in_invoice', day, 50000.0, 'VEU27TE', self.slovak)
        self.move('in_invoice', day, 60000.0, 'VEUTC', self.slovak)
        self.move('in_invoice', day, 70000.0, 'VEUTV', self.greek)
        self.move('in_invoice', day, 10000.0, 'VEU27S', self.unknown[0])
        self.move('in_invoice', day, 20000.0, 'VEU27S', self.unknown[1])
        self.move('in_invoice', day, 80000.0, 'VF')
        record = self.new_statement()
        self.assertEqual(self.lines(record), {
            ('01', '', 'SK2020317068'): 801, ('01', 'B', 'SK2020317068'): 300, ('01', 'R', 'EL094259216'): 400,
            ('03', '', 'EL094259216'): 500,
            ('02', '', 'SK2020317068'): 150, ('02', 'C', 'SK2020317068'): 60, ('02', 'V', 'EL094259216'): 70,
            ('04', '', 'AT0'): 30,
        })
        self.assertEqual(record.total_goods_out, 1501000)
        self.assertEqual(record.date_due, date(2026, 5, 20))
        self.assertIn('vat_unknown', record.check_ids.mapped('code'))
        self.assertIn('vat_return', record.check_ids.mapped('code'))
        self.new_return()
        record.action_run_checks()
        codes = record.check_ids.mapped('code')
        self.assertFalse([code for code in codes if code.startswith('difference') or code == 'vat_return'])

    def test_difference_with_the_vat_return(self):
        self.move('out_invoice', date(2026, 4, 10), 1000000.0, 'FEUT', self.slovak)
        self.new_return()
        self.move('out_invoice', date(2026, 4, 11), 50000.0, 'FEUT', self.slovak)
        self.assertIn('difference_01', self.new_statement().check_ids.mapped('code'))

    def test_missing_and_invalid_numbers(self):
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'FEUT', self.unknown[0])
        invalid = self.env['res.partner'].with_context(no_vat_validation=True).create({
            'name': 'Spatne', 'vat': 'SK123', 'country_id': self.env.ref('base.sk').id})
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'FEUT', invalid)
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'FEUT', self.customer)
        checks = {(check.code, check.partner_id.name) for check in self.new_statement().check_ids}
        self.assertIn(('vat', 'Dienst Eins'), checks)
        self.assertIn(('vat_invalid', 'Spatne'), checks)
        self.assertIn(('country', 'Vevo Kft.'), checks)

    def test_quarterly_limit(self):
        self.env['res.currency.rate'].create({
            'name': date(2026, 1, 1), 'currency_id': self.env.ref('base.EUR').id, 'company_id': self.company.id,
            'inverse_company_rate': 400.0})
        self.move('out_invoice', date(2026, 4, 10), 19900000.0, 'FEUT', self.slovak)
        record = self.new_statement(period='quarterly')
        self.assertNotIn('quarter_limit', record.check_ids.mapped('code'))
        self.move('out_invoice', date(2026, 5, 10), 200000.0, 'FEUT', self.slovak)
        record.action_run_checks()
        self.assertIn('quarter_limit', record.check_ids.mapped('code'))

    def test_correction_lists_the_changes(self):
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'FEUT', self.slovak)
        self.move('out_invoice', date(2026, 4, 10), 200000.0, 'FEUT', self.greek)
        self.move('out_invoice', date(2026, 4, 10), 300000.0, 'FEUSZ', self.greek)
        first = self.new_statement()
        self.greek.vat = 'EL123456783'
        self.move('out_invoice', date(2026, 4, 12), 50000.0, 'FEUT', self.greek)
        with self.assertRaises(ValidationError):
            self.new_statement()
        rows = [(row['sheet'], row['code'] + row['number'], row['base'], row['change'], row['reasons'])
                for row in self.new_statement(origin_id=first.id)._hu_rows()]
        self.assertEqual(rows, [
            ('01', 'EL094259216', 200, 'T', '1, 2'), ('01', 'EL123456783', 250, 'U', ''),
            ('03', 'EL094259216', 300, 'T', '1'), ('03', 'EL123456783', 300, 'U', '')])

    def test_excel_and_pdf(self):
        self.move('out_invoice', date(2026, 4, 10), 100000.0, 'FEUT', self.slovak)
        record = self.new_statement()
        record.action_export_xlsx()
        self.assertTrue(record.xlsx_file)
        html = self.env['ir.actions.report']._render_qweb_html('om_l10n_hu_a60.report_a60', record.ids)[0].decode()
        self.assertIn('2020317068', html)
