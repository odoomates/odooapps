from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import freeze_time, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

REPORT = 'om.dynamic.report.budget'


@tagged('post_install', '-at_install')
@freeze_time('2026-06-30')
class TestDynamicBudgetReport(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.costs = cls.env['account.budget.position'].create({
            'name': 'Costs', 'budget_type': 'expense',
            'account_ids': [Command.set(cls.company_data['default_account_expense'].ids)]})
        cls.sales = cls.env['account.budget.position'].create({
            'name': 'Sales', 'budget_type': 'revenue',
            'account_ids': [Command.set(cls.company_data['default_account_revenue'].ids)]})
        cls.before = cls._budget(2025, 1000.0, 4000.0)
        cls.budget = cls._budget(2026, 1200.0, 5000.0)
        cls.init_invoice('in_invoice', invoice_date='2025-03-01', amounts=[700.0], post=True)
        cls.bill = cls.init_invoice('in_invoice', invoice_date='2026-03-01', amounts=[300.0], post=True)
        cls.init_invoice('in_invoice', invoice_date='2026-04-01', amounts=[50.0])
        cls.init_invoice('out_invoice', invoice_date='2026-05-01', amounts=[2000.0], post=True)
        cls.options = {'date_preset': 'custom', 'date_from': '2026-01-01', 'date_to': '2026-12-31',
                       'budget_ids': cls.budget.ids}

    @classmethod
    def _budget(cls, year, costs, sales):
        start, middle, end = '%s-01-01' % year, '%s-06-30' % year, '%s-12-31' % year
        budget = cls.env['account.budget'].create({
            'name': 'Budget %s' % year, 'date_from': start, 'date_to': end,
            'line_ids': [
                Command.create({'position_id': cls.costs.id, 'date_from': start, 'date_to': middle,
                                'planned_amount': costs}),
                Command.create({'position_id': cls.costs.id, 'date_from': '%s-07-01' % year, 'date_to': end,
                                'planned_amount': costs}),
                Command.create({'position_id': cls.sales.id, 'date_from': start, 'date_to': middle,
                                'planned_amount': sales}),
            ],
        })
        budget.action_budget_confirm()
        return budget

    def test_figures_and_journal_items(self):
        Report = self.env[REPORT]
        report = Report.om_get_report(self.options)
        lines = {line['id']: line for line in report['lines']}
        expected = {'planned': 2400.0, 'theoretical': 1200.0, 'actual': 300.0, 'variance': 2100.0, 'used': 12.5}
        costs = lines['type-expense']['values']
        self.assertEqual({key: costs[key] for key in expected}, expected)
        self.assertEqual(lines['type-revenue']['values']['used'], 40.0)
        self.assertEqual({key: report['total']['values'][key] for key in ('planned', 'theoretical', 'actual')},
                         {'planned': 2600.0, 'theoretical': 3800.0, 'actual': 1700.0})
        expenses = self.budget.line_ids.filtered(lambda line: line.budget_type == 'expense')
        self.assertEqual(costs['actual'], sum(expenses.mapped('practical_amount')))

        position = 'type-expense|budget-%s|position-%s' % (self.budget.id, self.costs.id)
        items = Report.om_get_children(report['options'], position)['lines']
        self.assertEqual([item['open'] for item in items], [{'res_model': 'account.move', 'res_id': self.bill.id}])
        self.assertEqual(items[0]['values']['actual'], 300.0)
        action = Report.om_open_cell(report['options'], position, 'actual')
        self.assertEqual(self.env['account.move.line'].search(action['domain']).move_id, self.bill)

    def test_previous_budget(self):
        report = self.env[REPORT].om_get_report(
            {**self.options, 'compare': 'previous_budget', 'group_by': ['period']}, auto_unfold=True)
        costs = next(line for line in report['lines'] if line['id'] == 'type-expense')['values']
        self.assertEqual((costs['planned_cmp'], costs['actual_cmp'], costs['actual_delta']), (2000.0, 700.0, -400.0))
        # the first half of last year stands next to the first half of this one
        self.assertEqual(self.env[REPORT]._odr_previous_budget(self.budget), self.before)
        periods = report['children']['type-expense']['lines']
        self.assertEqual([line['values']['planned_cmp'] for line in periods], [1000.0, 1000.0])
        self.assertEqual([line['values']['planned'] for line in periods], [1200.0, 1200.0])

    def test_access(self):
        for group, allowed in (('account.group_account_readonly', True), ('account.group_account_invoice', False)):
            user = new_test_user(self.env, login='budget_%s' % group, groups=group,
                                 company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
            Report = self.env[REPORT].with_user(user)
            if allowed:
                self.assertTrue(Report.om_get_report(self.options)['lines'])
            else:
                with self.assertRaises(AccessError):
                    Report.om_get_report(self.options)
