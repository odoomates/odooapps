from types import SimpleNamespace

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPdfLayout(TransactionCase):

    def test_accounting_working_paper_uses_compact_layout(self):
        renderer = self.env['report.om_report_engine.report_dynamic']
        export = {'company': self.env.company, 'recipient': False}
        self.assertEqual(renderer._om_pdf_layout('accounting', export), 'om_report_engine.layout_accounting')

    def test_other_reports_keep_external_layout(self):
        renderer = self.env['report.om_report_engine.report_dynamic']
        export = {'company': self.env.company, 'recipient': False}
        self.assertEqual(renderer._om_pdf_layout('sales', export), 'web.external_layout')

    def test_partner_statement_keeps_external_layout(self):
        renderer = self.env['report.om_report_engine.report_dynamic']
        export = {'company': self.env.company, 'recipient': self.env.user.partner_id}
        self.assertEqual(renderer._om_pdf_layout('accounting', export), 'web.external_layout')

    def test_portrait_for_narrow_working_papers(self):
        renderer = self.env['report.om_report_engine.report_dynamic']
        layout = 'om_report_engine.layout_accounting'
        self.assertTrue(renderer._om_pdf_portrait(layout, [{'type': 'monetary'}] * 2))
        self.assertTrue(renderer._om_pdf_portrait(layout, [{'type': 'monetary'}] * 3))
        self.assertTrue(renderer._om_pdf_portrait(layout, [{'type': 'monetary'}] * 4))
        self.assertFalse(renderer._om_pdf_portrait(layout, [{'type': 'monetary'}] * 5))
        self.assertFalse(renderer._om_pdf_portrait(layout, [{'type': 'date'}] + [{'type': 'monetary'}] * 3))
        self.assertFalse(renderer._om_pdf_portrait('web.external_layout', [{'type': 'monetary'}]))

    def test_french_registry_uses_siren(self):
        renderer = self.env['report.om_report_engine.report_dynamic'].with_context(lang='en_US')
        company = SimpleNamespace(
            company_registry='123 456 789 00012', country_id=SimpleNamespace(code='FR'),
            partner_id=SimpleNamespace(), vat='FR00123456789',
        )
        self.assertEqual(renderer._om_company_identifier(company), 'SIREN: 123 456 789')

    def test_french_localisation_fields_use_siren(self):
        renderer = self.env['report.om_report_engine.report_dynamic'].with_context(lang='en_US')
        company = SimpleNamespace(
            country_id=SimpleNamespace(code='FR'), l10n_fr_siren='123456789',
            l10n_fr_siret='12345678900012', partner_id=SimpleNamespace(),
            vat='FR00123456789',
        )
        self.assertEqual(renderer._om_company_identifier(company), 'SIREN: 123 456 789')
        company.l10n_fr_siren = False
        self.assertEqual(renderer._om_company_identifier(company), 'SIREN: 123 456 789')
        company.l10n_fr_siret = False
        company.partner_id.l10n_fr_siren = '123456789'
        self.assertEqual(renderer._om_company_identifier(company), 'SIREN: 123 456 789')

    def test_company_identifier_fallbacks(self):
        renderer = self.env['report.om_report_engine.report_dynamic'].with_context(lang='en_US')
        company = SimpleNamespace(
            country_id=SimpleNamespace(code='FR'), partner_id=SimpleNamespace(),
            l10n_fr_siren='invalid', vat='FR00123456789',
        )
        self.assertEqual(renderer._om_company_identifier(company), 'VAT: FR00123456789')
        company.company_registry = 'ABC123'
        self.assertEqual(renderer._om_company_identifier(company), 'Registration number: ABC123')
        company.country_id.code = 'BE'
        company.l10n_fr_siren = '123456789'
        self.assertEqual(renderer._om_company_identifier(company), 'Registration number: ABC123')
        company.company_registry = False
        company.vat = False
        self.assertEqual(renderer._om_company_identifier(company), '')
