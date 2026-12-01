from datetime import date
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFiscalDates(TransactionCase):
    """ The server side of the ODOO.FISCALYEAR.START and ODOO.FISCALYEAR.END formulas of the dashboards. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'Fiscal Dates Company', 'fiscalyear_last_day': 31, 'fiscalyear_last_month': '3',
        })

    def _fiscal_dates(self, company_id, day):
        [result] = self.env['res.company'].get_fiscal_dates([{'company_id': company_id, 'date': day}])
        return result and (result['start'], result['end'])

    def test_the_fiscal_year_of_the_fiscal_year_end_setting(self):
        self.assertEqual(self._fiscal_dates(self.company.id, '2025-06-15'), (date(2025, 4, 1), date(2026, 3, 31)))
        self.assertEqual(self._fiscal_dates(self.company.id, '2025-03-31'), (date(2024, 4, 1), date(2025, 3, 31)))

    def test_the_fiscal_year_of_compute_fiscalyear_dates(self):
        def compute_fiscalyear_dates(company, current_date):
            return {'date_from': date(2025, 4, 1), 'date_to': date(2025, 12, 31)}

        with patch.object(type(self.env['res.company']), 'compute_fiscalyear_dates', compute_fiscalyear_dates):
            self.assertEqual(self._fiscal_dates(self.company.id, '2025-06-15'),
                             (date(2025, 4, 1), date(2025, 12, 31)))

    def test_the_current_company_without_a_company(self):
        company = self.env['res.company'].with_company(self.company)
        [result] = company.get_fiscal_dates([{'company_id': False, 'date': '2025-06-15'}])
        self.assertEqual((result['start'], result['end']), (date(2025, 4, 1), date(2026, 3, 31)))

    def test_nothing_for_a_company_that_does_not_exist(self):
        missing_id = self.env['res.company'].search([], order='id desc', limit=1).id + 1
        self.assertFalse(self._fiscal_dates(missing_id, '2025-06-15'))
