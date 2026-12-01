import importlib.util
import re

from odoo import Command
from odoo.tests import tagged
from odoo.tools import SQL, file_path

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


def _migration(name):
    """ :return: the module of the migration script `name` (e.g. '2.0.0/post-migrate.py') """
    path = file_path(f'om_account_budget/migrations/{name}')
    spec = importlib.util.spec_from_file_location('om_account_budget.migrations.' + name.replace('/', '.'), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestBudgetMigration(AccountTestInvoicingCommon):
    """ Budgets of the versions before 2.0.0 keep their meaning: costs were entered as negative amounts and every
    position was an expense one. """

    def test_upgrade_to_2_0_0_keeps_the_signs_and_the_types(self):
        expense_account = self.company_data['default_account_expense']
        revenue_account = self.company_data['default_account_revenue']
        Position = self.env['account.budget.position']
        expense_position = Position.create({'name': 'Old Costs', 'account_ids': [Command.set(expense_account.ids)]})
        revenue_position = Position.create({'name': 'Old Sales', 'account_ids': [Command.set(revenue_account.ids)]})
        mixed_position = Position.create({
            'name': 'Old Mixed', 'account_ids': [Command.set((expense_account | revenue_account).ids)]})
        budget = self.env['account.budget'].create({
            'name': 'Old Budget', 'date_from': '2026-01-01', 'date_to': '2026-12-31'})
        Line = self.env['account.budget.line']
        # a month each: lines of one position may not overlap
        lines = Line.create([{
            'budget_id': budget.id, 'position_id': position.id, 'planned_amount': 1.0,
            'date_from': f'2026-0{month}-01', 'date_to': f'2026-0{month}-28',
        } for month, position in enumerate(
            (expense_position, revenue_position, revenue_position, mixed_position, expense_position), start=1)])
        cost, sale, empty_sale, mixed, yearly_fee = lines
        self.env.flush_all()

        # what the rename of the models (pre-migrate) leaves: the old signed amounts, every position an expense one
        self.env.cr.execute(SQL(
            "UPDATE account_budget_position SET budget_type = 'expense' WHERE id IN %s",
            (expense_position | revenue_position | mixed_position)._ids))
        for line, amount, planned_date in ((cost, -500.0, None), (sale, 800.0, None), (empty_sale, 0.0, None),
                                           (mixed, 300.0, None), (yearly_fee, -1200.0, '2026-05-15')):
            self.env.cr.execute(SQL(
                "UPDATE account_budget_line SET planned_amount = %s, planned_date = %s, budget_type = 'expense',"
                " distribution = 'spread', warning_level = 'exceeded' WHERE id = %s",
                amount, planned_date, line.id))
        self.env.invalidate_all()

        migration = _migration('2.0.0/post-migrate.py')
        with self.assertLogs(migration.__name__, 'WARNING') as logs:
            migration.migrate(self.env.cr, '18.0.1.3')
        self.env.invalidate_all()
        # the line whose sign disagrees with its position is reported, to be checked by hand
        self.assertTrue(re.search(rf'\b{mixed.id}\b', '\n'.join(logs.output)), logs.output)

        # a position of income accounts only is a revenue one, any other account keeps it an expense one
        self.assertEqual(revenue_position.budget_type, 'revenue')
        self.assertEqual(expense_position.budget_type, 'expense')
        self.assertEqual(mixed_position.budget_type, 'expense')
        # the sign gives the type, the amount becomes positive; no amount is lost or doubled
        self.assertEqual([(line.budget_type, line.planned_amount) for line in lines], [
            ('expense', 500.0), ('revenue', 800.0), ('revenue', 0.0), ('revenue', 300.0), ('expense', 1200.0)])
        # a line with a paid date expects its whole amount on that date
        self.assertEqual(lines.mapped('distribution'), ['spread', 'spread', 'spread', 'spread', 'at_date'])
        self.assertEqual(set(lines.mapped('warning_level')), {'none'})
