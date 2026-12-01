from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFiscalYearDates(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'Fiscal Year Company', 'fiscalyear_last_day': 31, 'fiscalyear_last_month': '12',
        })

    def _create_fiscal_year(self, date_from, date_to, company=None):
        return self.env['account.fiscal.year'].create({
            'name': f'{date_from} - {date_to}',
            'date_from': date_from,
            'date_to': date_to,
            'company_id': (company or self.company).id,
        })

    def _fiscal_year_dates(self, day, company=None):
        dates = (company or self.company).compute_fiscalyear_dates(day)
        return dates['date_from'], dates['date_to']

    def test_without_records_the_fiscal_year_follows_the_setting(self):
        self.company.fiscalyear_last_month = '3'
        self.assertEqual(self._fiscal_year_dates(date(2025, 6, 15)), (date(2025, 4, 1), date(2026, 3, 31)))

    def test_the_record_of_the_date_is_its_fiscal_year(self):
        self._create_fiscal_year(date(2024, 4, 1), date(2025, 3, 31))
        self.assertEqual(self._fiscal_year_dates(date(2024, 6, 15)), (date(2024, 4, 1), date(2025, 3, 31)))
        self.assertEqual(self._fiscal_year_dates(date(2025, 3, 31)), (date(2024, 4, 1), date(2025, 3, 31)))

    def test_a_short_fiscal_year_after_a_change_of_year_end(self):
        self._create_fiscal_year(date(2024, 4, 1), date(2025, 3, 31))
        self._create_fiscal_year(date(2025, 4, 1), date(2025, 12, 31))
        self.assertEqual(self._fiscal_year_dates(date(2025, 2, 1)), (date(2024, 4, 1), date(2025, 3, 31)))
        self.assertEqual(self._fiscal_year_dates(date(2025, 6, 15)), (date(2025, 4, 1), date(2025, 12, 31)))
        self.assertEqual(self._fiscal_year_dates(date(2026, 6, 15)), (date(2026, 1, 1), date(2026, 12, 31)))

    def test_without_a_record_the_fiscal_year_starts_after_the_previous_record(self):
        self._create_fiscal_year(date(2024, 4, 1), date(2025, 3, 31))
        self.assertEqual(self._fiscal_year_dates(date(2025, 6, 15)), (date(2025, 4, 1), date(2025, 12, 31)))

    def test_without_a_record_the_fiscal_year_ends_before_the_next_record(self):
        self._create_fiscal_year(date(2025, 4, 1), date(2026, 3, 31))
        self.assertEqual(self._fiscal_year_dates(date(2025, 2, 1)), (date(2025, 1, 1), date(2025, 3, 31)))

    def test_without_a_record_the_fiscal_year_is_between_the_records(self):
        self._create_fiscal_year(date(2024, 11, 1), date(2025, 2, 28))
        self._create_fiscal_year(date(2025, 10, 1), date(2026, 9, 30))
        self.assertEqual(self._fiscal_year_dates(date(2025, 6, 15)), (date(2025, 3, 1), date(2025, 9, 30)))

    def test_the_records_of_another_company_are_ignored(self):
        other_company = self.env['res.company'].create({'name': 'Other Company'})
        self._create_fiscal_year(date(2024, 4, 1), date(2025, 3, 31), company=other_company)
        self.assertEqual(self._fiscal_year_dates(date(2024, 6, 15)), (date(2024, 1, 1), date(2024, 12, 31)))

    def test_a_branch_follows_the_records_of_its_parent_company(self):
        branch = self.env['res.company'].create({'name': 'Branch', 'parent_id': self.company.id})
        self._create_fiscal_year(date(2024, 4, 1), date(2025, 3, 31))
        self.assertEqual(self._fiscal_year_dates(date(2024, 6, 15), company=branch),
                         (date(2024, 4, 1), date(2025, 3, 31)))
