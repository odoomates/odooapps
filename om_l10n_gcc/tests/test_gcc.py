import datetime

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_gcc.models import gcc
from odoo.addons.om_l10n_gcc.models.ifrs_gcc import GccLayout


def date(text):
    return datetime.date.fromisoformat(text)


@tagged('post_install', '-at_install')
class TestGccFacts(TransactionCase):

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
