from datetime import date

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

REPORT = 'om.dynamic.report.cash.forecast'


@tagged('post_install', '-at_install')
class TestDynamicCashForecast(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.options = {'date_preset': 'custom', 'date_to': '2026-02-01', 'period_count': 3}
        cls._cash(cls.company_data, 5000.0)
        cls.invoice = cls._invoice('out_invoice', 1000.0, date(2026, 2, 20))
        cls._invoice('out_invoice', 300.0, date(2026, 1, 20))
        cls._invoice('in_invoice', 800.0, date(2026, 3, 10))
        cls._invoice('in_invoice', 50.0, date(2026, 3, 10), post=False)
        cls.salaries = cls.env['account.cash.forecast.item'].create({
            'name': 'Salaries', 'amount': 2000.0, 'date': date(2026, 1, 28), 'recurrence': 'monthly'})

    @classmethod
    def _cash(cls, data, amount):
        cls.env['account.move'].create({
            'journal_id': data['default_journal_misc'].id,
            'date': '2026-01-31',
            'line_ids': [
                Command.create({'account_id': data['default_journal_bank'].default_account_id.id, 'balance': amount}),
                Command.create({'account_id': data['default_account_revenue'].id, 'balance': -amount}),
            ],
        }).action_post()

    @classmethod
    def _invoice(cls, move_type, amount, due, post=True):
        move = cls.env['account.move'].create({
            'move_type': move_type,
            'partner_id': cls.partner_a.id,
            'invoice_date': '2026-01-15',
            'invoice_payment_term_id': False,
            'invoice_line_ids': [Command.create({'name': 'item', 'price_unit': amount, 'tax_ids': []})],
        })
        move.invoice_date_due = due
        if post:
            move.action_post()
        return move

    def _amounts(self, line):
        keys = ('overdue', 'period0', 'period1', 'period2', 'total')
        return [line['values'].get(key) for key in keys]

    def test_figures_and_documents(self):
        Report = self.env[REPORT]
        report = Report.om_get_report(self.options)
        lines = {line['id']: line for line in Report.om_export_data(report['options'], expand_all=True)['lines']}
        self.assertEqual(self._amounts(lines['opening']), [5000.0, 5300.0, 4300.0, 1500.0, None])
        self.assertEqual(self._amounts(lines['receipts|customers']), [300.0, 1000.0, 0.0, 0.0, 1300.0])
        self.assertEqual(self._amounts(lines['payments|suppliers']), [0.0, 0.0, -800.0, 0.0, -800.0])
        self.assertEqual(self._amounts(lines['payments|expected_out']), [0.0, -2000.0, -2000.0, -2000.0, -6000.0])
        self.assertEqual(self._amounts(lines['net']), [300.0, -1000.0, -2800.0, -2000.0, -5500.0])
        self.assertEqual(self._amounts(report['total']), [5300.0, 4300.0, 1500.0, -500.0, None])
        self.assertTrue(report['notice'], "the cash goes negative")

        # the printed report gives the same
        wizard = self.env['account.cash.forecast.report'].create({'date_from': '2026-02-01', 'period_count': 3})
        printed = self.env['report.om_account_cash_forecast.report_cash_forecast']._get_forecast(wizard)
        self.assertEqual(self._amounts(report['total'])[:4], printed['closing'])
        self.assertEqual([column['label'] for column in report['columns'][1:-1]], printed['columns'])

        # down to the documents
        document = next(line for line in lines.values() if line['id'].endswith('-%s' % self.invoice.id))
        self.assertEqual(document['open'], {'res_model': 'account.move', 'res_id': self.invoice.id})
        self.assertEqual(self._amounts(document), [0.0, 1000.0, 0.0, 0.0, 1000.0])
        action = Report.om_open_cell(report['options'], 'receipts|customers', 'period0')
        self.assertEqual(self.env['account.move'].search(action['domain']), self.invoice)
        action = Report.om_open_line(report['options'], 'payments|expected_out')
        self.assertEqual(self.env['account.cash.forecast.item'].search(action['domain']), self.salaries)

        # the options of the wizard
        report = Report.om_get_report({**self.options, 'overdue': 'exclude', 'include_drafts': True})
        self.assertEqual(self._amounts(report['total'])[:4], [None, 4000.0, 1150.0, -850.0])

    def test_companies_and_currencies(self):
        currency = self.setup_other_currency('EUR', rates=[('2026-01-01', 2.0)])
        other = self.setup_other_company(name='Other', currency_id=currency.id)
        self._cash(other, 600.0)
        companies = self.company_data['company'] | other['company']
        Report = self.env[REPORT].with_context(allowed_company_ids=companies.ids)
        report = Report.om_get_report(self.options)
        opening = next(line for line in report['lines'] if line['id'] == 'opening')
        self.assertEqual(opening['values']['overdue'], 5300.0, "600 in the other currency is 300 here")
        self.assertEqual(report['total']['values']['period2'], -200.0)

    def test_access(self):
        for group, allowed in (('account.group_account_user', True), ('base.group_user', False)):
            user = new_test_user(self.env, login='forecast_%s' % group, groups=group,
                                 company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
            Report = self.env[REPORT].with_user(user)
            if allowed:
                self.assertEqual(Report.om_get_report(self.options)['total']['values']['period2'], -500.0)
            else:
                with self.assertRaises(AccessError):
                    Report.om_get_report(self.options)
