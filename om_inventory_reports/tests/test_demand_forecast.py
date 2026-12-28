import math
from datetime import date, datetime

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

REPORT = 'om.inventory.report.forecast'


@tagged('post_install', '-at_install')
@freeze_time('2026-07-16 12:00:00')
class TestDemandForecast(TransactionCase):
    """On 16 July 2026 (a Thursday): 16 of the 31 days of July are left, today included."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context={**cls.env.context, 'tz': 'UTC', 'lang': 'en_US'})
        cls.company = cls.env['res.company'].create({'name': 'Forecast Company'})
        cls.env.user.company_ids |= cls.company
        cls.env = cls.env(context={**cls.env.context, 'allowed_company_ids': cls.company.ids})
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.warehouse_2 = cls.env['stock.warehouse'].create({
            'name': 'Second', 'code': 'SEC', 'company_id': cls.company.id})
        cls.stock = cls.warehouse.lot_stock_id
        cls.stock_2 = cls.warehouse_2.lot_stock_id
        cls.customers = cls.env.ref('stock.stock_location_customers')
        cls.vendors = cls.env.ref('stock.stock_location_suppliers')
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.manager = new_test_user(cls.env, 'forecast_manager', groups='stock.group_stock_manager',
                                    company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.user = new_test_user(cls.env, 'forecast_user', groups='stock.group_stock_user',
                                 company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])

    def _product(self, name='Forecast product', uom=None):
        return self.env['product.product'].create({
            'name': name, 'type': 'consu', 'is_storable': True, 'uom_id': (uom or self.unit).id})

    def _move(self, product, qty, day, source, dest, done=True, uom=None, **values):
        move = self.env['stock.move'].create({
            'name': product.name, 'product_id': product.id,
            'product_uom_qty': qty, 'product_uom': (uom or product.uom_id).id,
            'location_id': source.id, 'location_dest_id': dest.id, 'company_id': self.company.id,
            'date': datetime.combine(day, datetime.min.time()).replace(hour=10), **values})
        move._action_confirm()
        if done:
            move.quantity = qty
            move.picked = True
            move._action_done()
            moment = datetime.combine(day, datetime.min.time()).replace(hour=10)
            move.date = moment
            move.move_line_ids.date = moment
        # the report reads the tables
        self.env.flush_all()
        return move

    def _sell(self, product, quantities, stock=None, year=2026, last_month=6):
        """Quantities delivered on the 10th of each month, the last one in ``last_month``."""
        for index, qty in enumerate(reversed(quantities)):
            month = (year * 12 + last_month - 1) - index
            if qty:
                self._move(product, qty, date(month // 12, month % 12 + 1, 10), stock or self.stock, self.customers)

    def _rows(self, product, env=None, **options):
        report = (env or self.env)[REPORT]
        options = report._om_normalize_options({
            'product_ids': product.ids, 'service': '0', 'lead_days': 0, 'order_days': 0,
            'skip_stockouts': False, **options})
        return report._om_enrich_rows(report._om_get_rows(options), options)

    def _row(self, product, **options):
        rows = self._rows(product, **options)
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_history_and_forecast(self):
        product = self._product()
        self._move(product, 500, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [10, 0, 20, 30, 40])
        row = self._row(product, method='average')
        # since February; January has no sale but is a full period in stock
        self.assertEqual([row['past_%s' % i] for i in range(1, 4)], [40, 30, 20])
        self.assertEqual(row['used_periods'], 6)
        average = (0 + 10 + 0 + 20 + 30 + 40) / 6
        self.assertAlmostEqual(row['demand_1'], average)
        self.assertAlmostEqual(row['demand_0'], average * 16 / 31)
        self.assertEqual(row['closing'], 400)
        self.assertAlmostEqual(row['stock_0'], 400 - average * 16 / 31)
        self.assertAlmostEqual(row['stock_3'], 400 - average * 16 / 31 - average * 3)
        # the tests: May 30 from (0 10 0 20) is counted with April 20, June 40 from the months before
        tests = row['tests']
        self.assertAlmostEqual(tests['average']['error'], abs(20 - 10 / 3) + abs(30 - 30 / 4) + abs(40 - 60 / 5))
        self.assertEqual(tests['average']['actual'], 90)

    def test_best_method(self):
        product = self._product()
        self._move(product, 1000, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [10, 20, 30, 40, 50, 60])
        row = self._row(product)
        self.assertEqual(row['method_id'], 'trend')
        self.assertAlmostEqual(row['demand_1'], 80)
        self.assertAlmostEqual(row['error_sum'], 0)
        # a method chosen by the user stays, with its own error
        row = self._row(product, method='average')
        self.assertEqual(row['method_id'], 'average')
        self.assertAlmostEqual(row['error_sum'], 20 + 25 + 30)

    def test_last_year(self):
        product = self._product()
        self._move(product, 5000, date(2024, 1, 1), self.vendors, self.stock)
        self._sell(product, [50 if month == 8 else 5 for month in (7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6)] * 2)
        row = self._row(product, periods_ahead=12)
        self.assertEqual(row['method_id'], 'last_year')
        # August, then July next year: the July of last year, the one of this year is not over
        self.assertEqual([row['demand_%s' % i] for i in (1, 2, 12)], [50, 5, 5])

    def test_weeks(self):
        product = self._product()
        self._move(product, 100, date(2026, 6, 15), self.vendors, self.stock)
        # the Sunday belongs to the week before the Monday
        self._move(product, 7, date(2026, 7, 5), self.stock, self.customers)
        self._move(product, 4, date(2026, 7, 6), self.stock, self.customers)
        self._move(product, 9, date(2026, 7, 13), self.stock, self.customers)
        row = self._row(product, period='week', method='average')
        self.assertEqual([row['past_%s' % i] for i in range(1, 4)], [4, 7, 0])
        self.assertAlmostEqual(row['demand_1'], (0 + 0 + 7 + 4) / 4)
        # Thursday to Sunday
        self.assertAlmostEqual(row['demand_0'], 11 / 4 * 4 / 7)

    def test_returns(self):
        product = self._product()
        self._move(product, 100, date(2026, 3, 1), self.vendors, self.stock)
        sale = self._move(product, 10, date(2026, 4, 10), self.stock, self.customers)
        self._sell(product, [8])
        self._move(product, 3, date(2026, 6, 20), self.customers, self.stock, origin_returned_move_id=sale.id)
        self._move(product, 2, date(2026, 6, 21), self.customers, self.stock)
        row = self._row(product)
        # the return of the April delivery is April's, the one without delivery is June's
        self.assertEqual([row['past_%s' % i] for i in range(1, 4)], [6, 0, 7])
        row = self._row(product, deduct_returns=False)
        self.assertEqual([row['past_%s' % i] for i in range(1, 4)], [8, 0, 10])
        # a delivery that did not come from the stock, returned to it: no demand less
        dropship = self._move(product, 5, date(2026, 6, 5), self.vendors, self.customers)
        self._move(product, 5, date(2026, 6, 25), self.customers, self.stock, origin_returned_move_id=dropship.id)
        self.assertEqual(self._row(product)['past_1'], 6)

    def test_return_in_another_warehouse(self):
        product = self._product()
        self._move(product, 100, date(2026, 3, 1), self.vendors, self.stock)
        self._move(product, 100, date(2026, 3, 1), self.vendors, self.stock_2)
        sale = self._move(product, 10, date(2026, 5, 10), self.stock, self.customers)
        self._sell(product, [4], stock=self.stock_2)
        self._move(product, 4, date(2026, 6, 10), self.customers, self.stock_2, origin_returned_move_id=sale.id)
        rows = {row['warehouse_id']: row for row in self._rows(product)}
        self.assertEqual([rows[self.warehouse.id][key] for key in ('past_1', 'past_2')], [0, 6])
        self.assertEqual([rows[self.warehouse_2.id][key] for key in ('past_1', 'past_2')], [4, 0])

    def test_internal_moves_are_no_demand(self):
        product = self._product()
        shelf = self.env['stock.location'].create({'name': 'Shelf', 'location_id': self.stock.id})
        scrap = self.env['stock.location'].search([
            ('usage', '=', 'inventory'), ('company_id', '=', self.company.id)], limit=1)
        self._move(product, 100, date(2026, 3, 1), self.vendors, self.stock)
        self._move(product, 20, date(2026, 5, 10), self.stock, shelf)
        self._move(product, 30, date(2026, 5, 11), self.stock, self.stock_2)
        self._move(product, 5, date(2026, 5, 12), self.stock, scrap)
        self._sell(product, [6], stock=shelf)
        rows = {row['warehouse_id']: row for row in self._rows(product)}
        # the second warehouse used nothing: no line
        self.assertEqual(list(rows), [self.warehouse.id])
        self.assertEqual([rows[self.warehouse.id]['past_%s' % i] for i in (1, 2)], [6, 0])
        self.assertEqual(rows[self.warehouse.id]['closing'], 100 - 30 - 5 - 6)

    def test_companies_apart(self):
        product = self._product()
        self._move(product, 100, date(2026, 3, 1), self.vendors, self.stock)
        self._sell(product, [6])
        other = self.env['res.company'].create({'name': 'Other Forecast Company'})
        self.env.user.company_ids |= other
        other_env = self.env(context={**self.env.context, 'allowed_company_ids': other.ids})
        self.assertFalse(self._rows(product, env=other_env))
        # what another company moves between the same locations is not ours
        foreign = self._move(product, 9, date(2026, 6, 11), self.stock, self.customers)
        foreign.company_id = foreign.move_line_ids.company_id = other
        self.env.flush_all()
        self.assertEqual([row['past_1'] for row in self._rows(product)], [6])
        both = self.env(context={**self.env.context, 'allowed_company_ids': [other.id, self.company.id]})
        self.assertEqual([row['past_1'] for row in self._rows(product, env=both)], [15])

    def test_new_product(self):
        """Only the full periods since the first move count; none yet: no forecast, and said so."""
        product = self._product()
        self._move(product, 100, date(2026, 5, 20), self.vendors, self.stock)
        self._sell(product, [1, 8], last_month=6)
        self._move(product, 2, date(2026, 5, 25), self.stock, self.customers)
        row = self._row(product)
        self.assertEqual(row['used_periods'], 1)
        self.assertEqual(row['demand_1'], 8)
        self.assertTrue(row['short'])
        recent = self._product('Recent')
        self._move(recent, 10, date(2026, 7, 2), self.vendors, self.stock)
        self._move(recent, 4, date(2026, 7, 3), self.stock, self.customers)
        row = self._row(recent)
        self.assertEqual((row['status_id'], row['method_id'], row['demand_1']), ('new', False, 0))

    def test_units_of_measure(self):
        dozen = self.env.ref('uom.product_uom_dozen')
        product = self._product()
        self._move(product, 10, date(2026, 5, 1), self.vendors, self.stock, uom=dozen)
        self._move(product, 2, date(2026, 6, 10), self.stock, self.customers, uom=dozen)
        row = self._row(product)
        self.assertEqual((row['closing'], row['past_1']), (96, 24))
        # counted in dozens, sold by the unit
        by_dozen = self._product('By the dozen', uom=dozen)
        self._move(by_dozen, 10, date(2026, 5, 1), self.vendors, self.stock)
        self._move(by_dozen, 18, date(2026, 6, 10), self.stock, self.customers, uom=self.unit)
        row = self._row(by_dozen)
        self.assertEqual((row['closing'], row['past_1']), (8.5, 1.5))

    def test_rounding(self):
        Report = self.env[REPORT]
        self.assertEqual(Report._om_round_up(10.01, self.unit), 11)
        self.assertEqual(Report._om_round_up(10.0000001, self.unit), 10)
        self.assertEqual(Report._om_round_up(1.2, self.env.ref('uom.product_uom_dozen')), 2)
        self.assertAlmostEqual(Report._om_round_up(10.011, self.env.ref('uom.product_uom_kgm')), 10.02)

    def test_periods_without_stock(self):
        product = self._product()
        self._move(product, 60, date(2026, 1, 1), self.vendors, self.stock)
        self._move(product, 30, date(2026, 2, 10), self.stock, self.customers)
        # the last 30 go on 5 March, the next receipt is on 1 May
        self._move(product, 30, date(2026, 3, 5), self.stock, self.customers)
        self._move(product, 200, date(2026, 5, 1), self.vendors, self.stock)
        self._sell(product, [30, 60])
        row = self._row(product, method='average')
        self.assertAlmostEqual(row['demand_1'], (0 + 30 + 30 + 0 + 30 + 60) / 6)
        row = self._row(product, method='average', skip_stockouts=True)
        # on average 30 in stock: April, empty, sold less; March, empty for 26 days, sold as much
        self.assertEqual(row['skipped_stockout'], 1)
        self.assertAlmostEqual(row['demand_1'], (0 + 30 + 30 + 30 + 60) / 5)

    def test_exceptional_periods(self):
        product = self._product()
        self._move(product, 5000, date(2025, 10, 1), self.vendors, self.stock)
        self._sell(product, [10, 10, 10, 10, 1000, 10, 10, 10, 10])
        self.assertAlmostEqual(self._row(product, method='average')['demand_1'], 1080 / 9)
        row = self._row(product, method='average', skip_outliers=True)
        self.assertEqual((row['demand_1'], row['skipped_outlier']), (10, 1))

    def test_suggested_quantity(self):
        """31 units a month in August, 1 a day; lead time 20 days, order for 30 days."""
        product = self._product()
        self._move(product, 10000, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [31, 31, 31, 31, 31, 31])
        self._move(product, 10000 - 6 * 31 - 10, date(2026, 7, 1), self.stock, self.vendors)
        row = self._row(product, lead_days=20, order_days=30)
        self.assertEqual(row['closing'], 10)
        # 16 July + 20 days: 4 August; + 50 days: 3 September (31 in August, 4 days of 31 / 30 in September)
        lead = 16 + 4
        full = 16 + 31 + 3 * 31 / 30
        self.assertEqual(row['new_min'], lead)
        self.assertEqual(row['new_max'], math.ceil(full))
        self.assertEqual(row['suggested'], math.ceil(full - 10))
        self.assertEqual(row['status_id'], 'order')
        # a receipt of 5 in time is not enough, one of 10 is; a late one is taken off what is ordered
        receipt = self._move(product, 5, date(2026, 7, 30), self.vendors, self.stock, done=False)
        self.assertEqual(self._row(product, lead_days=20, order_days=30)['suggested'], math.ceil(full - 15))
        receipt.product_uom_qty = 10
        self.env.flush_all()
        row = self._row(product, lead_days=20, order_days=30)
        self.assertEqual((row['suggested'], row['status_id']), (0, 'enough'))
        receipt.date = datetime(2026, 8, 20, 10)
        self.env.flush_all()
        self.assertEqual(self._row(product, lead_days=20, order_days=30)['suggested'], math.ceil(full - 20))

    def test_planned_moves(self):
        product = self._product()
        self._move(product, 1000, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [31, 31, 31, 31, 31, 31])
        self._move(product, 50, date(2026, 8, 5), self.stock, self.customers, done=False)
        self._move(product, 20, date(2026, 8, 6), self.stock, self.stock_2, done=False)
        self._move(product, 40, date(2026, 7, 1), self.vendors, self.stock, done=False)
        row = self._row(product)
        stock = 1000 - 6 * 31
        self.assertAlmostEqual(row['stock_0'], stock + 40 - 16)
        # 50 ordered by customers are more than the 31 expected; the transfer comes on top
        self.assertAlmostEqual(row['stock_1'], stock + 40 - 16 - 50 - 20)
        self.assertEqual((row['demand_1'], row['outgoing_1'], row['incoming_0']), (31, 70, 40))

    def test_safety_stock(self):
        product = self._product()
        self._move(product, 1000, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [10, 12, 8, 10, 11, 9])
        row = self._row(product, method='average', service='95', lead_days=30)
        # tests: 10 from 10, 11 from 10, 9 from 10.2
        error = math.sqrt((0 + 1 + 1.2 ** 2) / 3)
        self.assertAlmostEqual(row['safety'], 1.6449 * error * math.sqrt(30 / (365.25 / 12)), 4)

    def test_lead_time(self):
        """The delay of the rules that resupply the warehouse, not the days of the options."""
        product = self._product()
        self._move(product, 100, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [10])
        transit = self.env['stock.location'].search([
            ('usage', '=', 'transit'), ('company_id', '=', self.company.id)], limit=1)
        route = self.env['stock.route'].create({
            'name': 'Resupply in 9 days', 'product_selectable': True, 'company_id': self.company.id,
            'rule_ids': [Command.create({
                'name': 'Resupply', 'action': 'pull', 'delay': 9, 'location_src_id': transit.id,
                'location_dest_id': self.stock.id, 'picking_type_id': self.warehouse.int_type_id.id,
                'company_id': self.company.id})],
        })
        self.assertEqual(self._row(product, lead_days=4)['lead_time'], 4)
        product.route_ids = route
        self.assertEqual(self._row(product, lead_days=4)['lead_time'], 9)
        # the same for who may only read the stock
        row, = self._rows(product, env=self.env(user=self.user), lead_days=4)
        self.assertEqual(row['lead_time'], 9)

    def _wizard(self, product, user=None, **options):
        report = self.env[REPORT].with_user(user or self.manager)
        action = report.om_report_button({
            'product_ids': product.ids, 'service': '0', 'lead_days': 20, 'order_days': 30, **options}, 'set_rules')
        return self.env[action['res_model']].with_user(user or self.manager).browse(action['res_id'])

    def test_set_rules(self):
        Rule = self.env['stock.warehouse.orderpoint']
        product, other = self._product(), self._product('Other')
        for item in (product, other):
            self._move(item, 1000, date(2026, 1, 1), self.vendors, self.stock)
            self._sell(item, [31, 31, 31, 31, 31, 31])
        rule = Rule.create({'product_id': product.id, 'warehouse_id': self.warehouse.id,
                            'location_id': self.stock.id, 'product_min_qty': 3, 'product_max_qty': 7})
        wizard = self._wizard(product + other)
        lines = {line.product_id: line for line in wizard.line_ids}
        self.assertEqual((lines[product].old_min, lines[product].old_max), (3, 7))
        self.assertEqual((lines[product].new_min, lines[product].new_max), (20, 51))
        # opening the window wrote nothing
        self.assertEqual((rule.product_min_qty, rule.product_max_qty), (3, 7))
        self.assertFalse(Rule.search([('product_id', '=', other.id)]))
        lines[other].selected = False
        wizard.action_apply()
        self.assertEqual((rule.product_min_qty, rule.product_max_qty, rule.trigger), (20, 51, 'auto'))
        self.assertFalse(Rule.search([('product_id', '=', other.id)]))
        self._wizard(other).action_apply()
        created = Rule.search([('product_id', '=', other.id)])
        self.assertEqual((created.product_min_qty, created.product_max_qty, created.trigger, created.location_id),
                         (20, 51, 'manual', self.stock))
        self.env.flush_all()
        # nothing left to change
        with self.assertRaises(UserError):
            self._wizard(product + other)

    def test_set_rules_changed_meanwhile(self):
        product = self._product()
        self._move(product, 1000, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [31, 31, 31, 31, 31, 31])
        rule = self.env['stock.warehouse.orderpoint'].create({
            'product_id': product.id, 'warehouse_id': self.warehouse.id, 'location_id': self.stock.id,
            'product_min_qty': 3, 'product_max_qty': 7})
        wizard = self._wizard(product)
        rule.product_max_qty = 9
        with self.assertRaises(UserError):
            wizard.action_apply()
        self.assertEqual(rule.product_min_qty, 3)

    @mute_logger('odoo.tools.translate')
    def test_set_rules_rights(self):
        product = self._product()
        self._move(product, 1000, date(2026, 1, 1), self.vendors, self.stock)
        self._sell(product, [31, 31, 31])
        report = self.env[REPORT].with_user(self.user)
        result = report.om_get_report({'product_ids': product.ids}, auto_unfold=True)
        self.assertFalse(result['buttons'])
        self.assertFalse(report.om_report_button({'product_ids': product.ids}, 'set_rules'))
        line = next(lines['lines'][0] for lines in result['children'].values())
        self.assertFalse(line.get('actions'))
        with self.assertRaises(AccessError):
            report.om_line_button({'product_ids': product.ids}, line['id'], 'set_rules')

    @mute_logger('odoo.tools.translate')
    def test_drill_down(self):
        product = self._product()
        self._move(product, 100, date(2026, 3, 1), self.vendors, self.stock)
        sale = self._move(product, 10, date(2026, 5, 10), self.stock, self.customers)
        back = self._move(product, 4, date(2026, 6, 10), self.customers, self.stock, origin_returned_move_id=sale.id)
        last = self._move(product, 7, date(2026, 6, 12), self.stock, self.customers)
        report = self.env[REPORT]
        options = {'product_ids': product.ids, 'group_by': ['product']}
        line_id = report.om_get_report(options)['lines'][0]['id']
        action = report.om_open_cell(options, line_id, 'past_2')
        self.assertEqual(self.env['stock.move.line'].search(action['domain']), (sale | back).move_line_ids)
        action = report.om_open_line(options, line_id)
        self.assertEqual(self.env['stock.move.line'].search(action['domain']), (sale | back | last).move_line_ids)
        # unfolded: the methods side by side
        lines = report.om_get_children(options, line_id)['lines']
        self.assertEqual([line['name'] for line in lines], ["Average", "Weighted average", "Trend"])
