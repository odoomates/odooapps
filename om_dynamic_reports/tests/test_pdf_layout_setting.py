from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPdfLayoutSetting(TransactionCase):

    def test_compact_pdf_setting(self):
        params = self.env['ir.config_parameter'].sudo()
        Settings = self.env['res.config.settings']
        compact_param = 'om_report_engine.compact_accounting_pdf'
        classic_param = 'om_dynamic_reports.show_pdf_reports'

        params.set_bool(classic_param, True)

        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                settings = Settings.create({
                    'om_compact_accounting_pdf': enabled,
                    'om_show_pdf_reports': True,
                })
                settings.set_values()

                self.assertEqual(params.get_bool(compact_param), enabled)
                self.assertTrue(params.get_bool(classic_param))
                self.assertEqual(
                    Settings.default_get(['om_compact_accounting_pdf'])['om_compact_accounting_pdf'],
                    enabled,
                )
