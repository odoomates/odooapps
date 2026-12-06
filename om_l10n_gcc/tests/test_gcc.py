import datetime

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_gcc.models import gcc
from odoo.addons.om_l10n_gcc.models.ifrs_gcc import GccLayout
from odoo.addons.om_l10n_gcc.parsers.gcc_bank import GccBankReader


def date(text):
    return datetime.date.fromisoformat(text)


@tagged('post_install', '-at_install')
class TestGccFacts(TransactionCase):

    def test_ibans(self):
        self.assertEqual(gcc.iban_parts('AE07 0331 2345 6789 0123 456'),
                         {'country': 'AE', 'bank_code': '033', 'account': '1234567890123456'})
        self.assertEqual(gcc.iban_parts('SA0380000000608010167519')['bank_code'], '80')
        self.assertEqual(gcc.iban_parts('BH67BMAG00001299123456')['bank_code'], 'BMAG')
        self.assertEqual(gcc.iban_parts('KW81CBKU0000000000001234560101')['bank_code'], 'CBKU')
        self.assertEqual(gcc.iban_parts('QA58DOHB00001234567890ABCDEFG')['bank_code'], 'DOHB')
        # wrong check digits, wrong length, not a GCC IBAN
        self.assertIsNone(gcc.iban_parts('AE08 0331 2345 6789 0123 456'))
        self.assertIsNone(gcc.iban_parts('SA03800000006080101675'))
        self.assertIsNone(gcc.iban_parts('GB29NWBK60161331926819'))

    def test_tax_numbers(self):
        self.assertIsNone(gcc.tax_number_problem('sa', '310123456700003'))
        self.assertEqual(gcc.tax_number_problem('sa', '410123456700003'), 'format')
        self.assertIsNone(gcc.tax_number_problem('ae', '100-1234-5678-9003'))
        self.assertEqual(gcc.tax_number_problem('om', '1234'), 'format')
        self.assertEqual(gcc.tax_number_problem('bh', ''), 'missing')
        self.assertIsNone(gcc.tax_number_problem('qa', 'anything'))

    def test_due_dates(self):
        self.assertEqual(gcc.due_date('ae', date('2026-03-31')), date('2026-04-28'))
        self.assertEqual(gcc.due_date('sa', date('2026-01-31')), date('2026-02-28'))
        self.assertEqual(gcc.due_date('bh', date('2026-03-31')), date('2026-04-30'))
        self.assertEqual(gcc.due_date('om', date('2026-03-31')), date('2026-04-30'))
        self.assertIsNone(gcc.due_date('kw', date('2026-03-31')))


ARABIC_TABLE = """كشف حساب
رقم الحساب,SA0380000000608010167519
العملة,SAR
رصيد افتتاحي,١٠٠٠٫٠٠

التاريخ,البيان,مدين,دائن,الرصيد
02/03/2026,تحويل وارد من شركة الأمل,,"٢٬٥٠٠٫٠٠","3,500.00"
05/03/2026,سحب نقدي,100.00 ر.س,,"3,400.00"
"""


class SaudiTestReader(GccBankReader):
    country = 'SA'
    statement_key = 'om_test_gcc_bank'


@tagged('post_install', '-at_install')
class TestGccBankReader(TransactionCase):

    def test_arabic_statement(self):
        statement = SaudiTestReader().parse(ARABIC_TABLE.encode(), 'statement.csv')[0]
        self.assertEqual(statement['account_number'], 'SA0380000000608010167519')
        self.assertEqual(statement['currency_code'], None)
        self.assertEqual((statement['balance_start'], statement['balance_end_real']), (1000.0, 3400.0))
        transactions = statement['transactions']
        self.assertEqual([transaction['amount'] for transaction in transactions], [2500.0, -100.0])
        # the narration keeps its spelling
        self.assertEqual(transactions[0]['payment_ref'], 'تحويل وارد من شركة الأمل')
        self.assertEqual(transactions[0]['unique_import_id'], 'SA:2026-03-02:2500.00:3500.00')

    def test_foreign_file_is_left_to_other_readers(self):
        table = ARABIC_TABLE.replace('SA0380000000608010167519', 'AE070331234567890123456').replace(
            'العملة,SAR', 'العملة,AED')
        self.assertIsNone(SaudiTestReader().parse(table.encode(), 'statement.csv'))

    def test_journal_of_an_iban(self):
        reader = SaudiTestReader()
        self.assertEqual((reader.iban_length, reader.iban_bank_length, reader.currencies), (24, 2, ('SAR',)))
        self.assertEqual(reader.iban_parts('SA0380000000608010167519')['account'], '000000608010167519')
        self.assertIsNone(reader.iban_parts('AE070331234567890123456'))


@tagged('post_install', '-at_install')
class TestGccReturnsAndStatements(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.oman = cls.env.ref('base.om')
        cls.company.write({'account_fiscal_country_id': cls.oman.id, 'country_id': cls.oman.id,
                           'vat': '12345'})
        cls.report = cls.env['account.report'].create({
            'name': 'GCC Test Return',
            'root_report_id': cls.env.ref('account.generic_tax_report').id,
            'country_id': cls.oman.id,
        })
        line = cls.env['account.report.line'].create({
            'report_id': cls.report.id, 'name': '3(a) Exports', 'code': 'om_3a',
            'expression_ids': [Command.create({'label': 'base', 'engine': 'tax_tags', 'formula': '-T3A'})],
        })
        cls.export_line = line
        tags = cls.env['account.account.tag']._get_tax_tags('T3A', cls.oman.id)
        repartition = [
            Command.create({'repartition_type': 'base', 'tag_ids': [Command.set(tags.ids)]}),
            Command.create({'repartition_type': 'tax'}),
        ]
        cls.export_tax = cls.env['account.tax'].create({
            'name': 'Export 0%', 'amount': 0.0, 'type_tax_use': 'sale', 'company_id': cls.company.id,
            'country_id': cls.oman.id,
            'tax_group_id': cls.env['account.tax.group'].create({
                'name': 'VAT 0%', 'country_id': cls.oman.id, 'company_id': cls.company.id}).id,
            'invoice_repartition_line_ids': repartition, 'refund_repartition_line_ids': repartition,
        })
        cls.partner_a.country_id = cls.oman
        cls.partner_b.country_id = cls.env.ref('base.in')
        for partner in (cls.partner_a, cls.partner_b):
            invoice = cls.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': partner.id, 'invoice_date': '2026-02-10',
                'invoice_line_ids': [Command.create({'name': 'Goods', 'quantity': 1, 'price_unit': 100.0,
                                                     'tax_ids': [Command.set(cls.export_tax.ids)]})],
            })
            invoice.action_post()

    def test_return_of_a_gcc_company(self):
        tax_return = self.env['om.tax.return'].create({
            'company_id': self.company.id, 'report_id': self.report.id, 'period_type': 'quarterly',
            'date_from': '2026-01-01'})
        self.assertEqual(tax_return.date_due, fields.Date.to_date('2026-04-30'))
        tax_return.action_compute()
        self.assertEqual(tax_return._om_gcc_categories(), {self.export_line: 'exports'})
        partner_checks = tax_return.check_ids.filtered(lambda check: check.code == 'gcc_partner_country')
        self.assertEqual(partner_checks.partner_id, self.partner_a)
        self.assertIn('gcc_company_vat', tax_return.check_ids.mapped('code'))

    def test_statements_of_a_gcc_company(self):
        Report = self.env['om.ifrs.report']
        self.assertIs(Report._ifrs_layout_of(self.company), GccLayout)
        self.assertEqual(Report.with_company(self.company)._ifrs_second_lang(), 'ar_001')
        label = Report.with_company(self.company)._ifrs_label({'labels': 'bilingual'},
                                                              GccLayout.CATEGORY_LABELS['cash'])
        self.assertEqual(label, 'Cash and cash equivalents / النقد وما يعادله')
        label = Report.with_company(self.company)._ifrs_label({'labels': 'bilingual'},
                                                              GccLayout.CATEGORY_LABELS['eosb'])
        self.assertTrue(label.startswith("Employees' end of service benefits / "), label)
