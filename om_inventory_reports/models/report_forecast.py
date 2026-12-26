import math
from bisect import bisect_right
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL
from odoo.tools.misc import format_date
from odoo.tools.translate import LazyTranslate

from ..lib import forecast as fc

_lt = LazyTranslate(__name__)

# the factor of the safety stock for each service level (normal distribution, one side)
SERVICE_FACTORS = {'0': 0.0, '90': 1.2816, '95': 1.6449, '98': 2.0537, '99': 2.3263}
# planned moves: confirmed, not done yet
PLANNED_STATES = ('waiting', 'confirmed', 'partially_available', 'assigned')
# the delays the stock rules add when there is no vendor or no bill of materials: not a lead time
UNKNOWN_DELAYS = ('no_vendor_found_delay', 'no_bom_found_delay')


class OmInventoryReportForecast(models.AbstractModel):
    """The demand to expect in the next weeks or months, from the past ones, the
    stock it leaves, and what to order for it.

    One row per product and warehouse: each warehouse is forecast on its own
    demand. The demand is what was delivered to customers and consumed in
    production, less what customers returned; a move between two locations of
    the company is none. The calculation itself is in lib/forecast.py.
    """
    _name = 'om.inventory.report.forecast'
    _inherit = 'om.inventory.report'
    _description = 'Demand Forecast Report'

    _report_key = 'forecast'
    _report_name = _lt('Demand Forecast')
    _report_section = 'stock'
    _report_sequence = 48
    _report_icon = 'show_chart'
    _report_description = _lt('The demand of the next weeks or months from the past ones, with the stock it leaves '
                              'and what to order.')
    _report_date_mode = 'none'
    _report_filters = ('warehouse', 'product', 'category')
    _report_group_by = ('status', 'warehouse', 'category', 'product')
    _report_default_group_by = ('status', 'product')
    _report_extra_options = {
        'periods_ahead': 3, 'past_shown': 3, 'history_months': 24, 'window': 12, 'lead_days': 7, 'order_days': 30,
        'skip_stockouts': True, 'skip_outliers': False, 'deduct_returns': True, 'only_to_order': False,
    }
    _report_expand_default = True
    _report_has_details = True
    _report_bar_column = 'suggested'

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    @api.model
    def _om_method_labels(self):
        return {
            'average': self.env._("Average"),
            'weighted': self.env._("Weighted average"),
            'trend': self.env._("Trend"),
            'last_year': self.env._("Same season last year"),
        }

    @api.model
    def _om_choices(self):
        labels = self._om_method_labels()
        return [
            {'key': 'period', 'label': self.env._("By"), 'icon': 'calendar_today', 'menu': 'bar', 'default': 'month',
             'choices': [['week', self.env._("Week")], ['month', self.env._("Month")]]},
            {'key': 'method', 'label': self.env._("Method"), 'icon': 'show_chart', 'menu': 'bar', 'default': 'best',
             'choices': [['best', self.env._("Best for each product")]] + [[key, labels[key]] for key in fc.METHODS]},
            {'key': 'service', 'label': self.env._("Service level (safety stock)"), 'default': '95', 'choices': [
                ['0', self.env._("No safety stock")], ['90', "90 %"], ['95', "95 %"], ['98', "98 %"], ['99', "99 %"],
            ]},
        ]

    @api.model
    def _om_toggles(self):
        return [
            {'key': 'only_to_order', 'label': self.env._("Only products to order")},
            {'key': 'skip_stockouts', 'label': self.env._("Leave out periods without stock")},
            {'key': 'skip_outliers', 'label': self.env._("Leave out exceptional periods")},
            {'key': 'deduct_returns', 'label': self.env._("Deduct customer returns")},
        ]

    @api.model
    def _om_extra_options_meta(self, options):
        return [
            {'key': 'periods_ahead', 'label': self.env._("Periods to forecast"), 'min': 1, 'max': 12, 'step': 1},
            {'key': 'past_shown', 'label': self.env._("Past periods shown"), 'min': 0, 'max': 12, 'step': 1},
            {'key': 'history_months', 'label': self.env._("Months of history"), 'min': 3, 'max': 60, 'step': 1},
            {'key': 'window', 'label': self.env._("Periods in averages and trend"), 'min': 2, 'max': 60, 'step': 1},
            {'key': 'lead_days', 'label': self.env._("Lead time when unknown (days)"), 'min': 0, 'max': 365, 'step': 1},
            {'key': 'order_days', 'label': self.env._("Order for (days)"), 'min': 0, 'max': 365, 'step': 1},
        ]

    @api.model
    def _om_clean_options(self, options):
        # a warehouse is forecast as a whole: no location carried over from another report
        options['location_ids'] = []
        return options

    @api.model
    def _om_subtitle(self, options):
        calendar = self._om_calendar(options)
        return self.env._(
            "Demand from %(start)s to %(end)s, forecast to %(until)s",
            start=self._om_format_date(calendar['past'][0]),
            end=self._om_format_date(calendar['past'][-1] - timedelta(1)),
            until=self._om_format_date(calendar['ahead'][options['periods_ahead'] + 1] - timedelta(1)))

    @api.model
    def _om_filter_summary(self, options):
        settings = ', '.join('%s: %s' % (spec['label'], options[spec['key']]) for spec in self._om_numbers())
        return super()._om_filter_summary(options) + [(self.env._("Settings"), settings)]

    @api.model
    def _om_formulas(self):
        """How the figures are worked out, for the PDF and the dialog of the reordering rules."""
        return [
            self.env._("Forecast Error: what the method was wrong by on the last periods (6 at most), each forecast "
                       "from the periods before it only, as a share of what was used."),
            self.env._("Safety Stock = factor of the service level × typical error of a period × "
                       "√(lead time in periods)."),
            self.env._("Minimum = forecast demand of the lead time + safety stock. "
                       "Maximum = minimum + forecast demand of the days to order for."),
            self.env._("Suggested = what is missing to reach the maximum with the stock and what is planned, when the "
                       "stock falls under the minimum within the lead time. Confirmed deliveries count when they "
                       "are more than the forecast."),
        ]

    @api.model
    def _om_export_extra(self, options):
        return {**super()._om_export_extra(options), 'note': ' '.join(self._om_formulas())}

    # ------------------------------------------------------------------
    # Periods
    # ------------------------------------------------------------------

    @api.model
    def _om_calendar(self, options):
        """The periods: 'past' the first days of the past ones and of the one running now, 'ahead' the first
        days of the one running now and of the next ones, enough for the suggested quantity; the last
        date of each list ends its last period. 'season': how many periods make a year."""
        today = fields.Date.context_today(self)
        if options['period'] == 'week':
            now = today - timedelta(days=today.weekday())
            step = relativedelta(weeks=1)
            count = max(round(options['history_months'] * 365.25 / 12 / 7), 1)
        else:
            now = today.replace(day=1)
            step = relativedelta(months=1)
            count = options['history_months']
        ahead = [now + step * index for index in range(options['periods_ahead'] + 2)]
        return {
            'today': today,
            'past': [now - step * index for index in range(count, -1, -1)],
            'ahead': ahead,
            'step': step,
            'season': 52 if options['period'] == 'week' else 12,
            'days': 7 if options['period'] == 'week' else 365.25 / 12,
        }

    @api.model
    def _om_period_name(self, start, options):
        if options['period'] == 'week':
            year, week, _day = start.isocalendar()
            return self.env._("W%(week)s %(year)s", week='%02d' % week, year=year)
        return format_date(self.env, start, date_format='MMM yyyy')

    # ------------------------------------------------------------------
    # Data: one key (product id, warehouse id or False) per row
    # ------------------------------------------------------------------

    @api.model
    def _om_forecast_conditions(self, options):
        conditions = [
            SQL("sml.state = 'done'"),
            SQL("pt.is_storable"),
            SQL("pp.active"),
            SQL("sml.company_id = ANY(%s)", self.env.companies.ids),
        ]
        product_ids = self._om_product_ids(options)
        if product_ids is not None:
            conditions.append(SQL("sml.product_id = ANY(%s)", product_ids))
        return SQL(" AND ").join(conditions)

    @api.model
    def _om_local_day(self, column):
        """The day of a datetime column in the time zone of the user."""
        tz = self.env.context.get('tz') or self.env.user.tz or 'UTC'
        return SQL("(%s AT TIME ZONE 'UTC' AT TIME ZONE %s)::date", column, tz)

    @api.model
    def _om_demand_lines(self, options, date_from, date_to):
        """SQL of the move lines that make the demand from a day to the one before ``date_to``: id, product_id,
        warehouse_id, day and qty, in the product's unit.

        What a customer returned counts as less demand on the day, and in the warehouse, of the delivery
        it returns, or of the return itself when it names none. The return of a delivery that did not
        come from the stock (a dropshipping) does not count.
        """
        params = {
            'where': self._om_forecast_conditions(options),
            'locs': self._om_location_ids(options),
            'start': self._om_datetime_start(date_from),
            'end': self._om_datetime_start(date_to),
        }
        query = SQL("""
            SELECT sml.id, sml.product_id, src.warehouse_id, %(day)s AS day, sml.quantity_product_uom AS qty
              FROM stock_move_line sml
              JOIN stock_move sm ON sm.id = sml.move_id
              JOIN stock_location src ON src.id = sml.location_id
              JOIN stock_location dest ON dest.id = sml.location_dest_id
              JOIN product_product pp ON pp.id = sml.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
             WHERE %(where)s AND sml.location_id = ANY(%(locs)s) AND dest.usage IN ('customer', 'production')
               AND sm.scrap_id IS NULL
               AND sml.date >= %(start)s AND sml.date < %(end)s
        """, day=self._om_local_day(SQL("sml.date")), **params)
        if not options['deduct_returns']:
            return query
        return SQL("""
            %(query)s
            UNION ALL
            SELECT sml.id, sml.product_id, origin_src.warehouse_id, %(day)s AS day, -sml.quantity_product_uom AS qty
              FROM stock_move_line sml
              JOIN stock_move sm ON sm.id = sml.move_id
         LEFT JOIN stock_move origin ON origin.id = sm.origin_returned_move_id
              JOIN stock_location src ON src.id = sml.location_id
              JOIN stock_location dest ON dest.id = sml.location_dest_id
              JOIN stock_location origin_src ON origin_src.id = COALESCE(origin.location_id, sml.location_dest_id)
              JOIN product_product pp ON pp.id = sml.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
             WHERE %(where)s AND src.usage = 'customer' AND dest.usage = 'internal'
               AND COALESCE(origin.location_id, sml.location_dest_id) = ANY(%(locs)s)
               AND COALESCE(origin.date, sml.date) >= %(start)s AND COALESCE(origin.date, sml.date) < %(end)s
        """, query=query, day=self._om_local_day(SQL("COALESCE(origin.date, sml.date)")), **params)

    @api.model
    def _om_past_demand(self, options, calendar):
        """{key: [quantity used in each past period]}"""
        starts = [day.toordinal() for day in calendar['past']]
        self.env.cr.execute(SQL("""
            SELECT l.product_id, l.warehouse_id, l.day, SUM(l.qty) FROM (%s) l
          GROUP BY l.product_id, l.warehouse_id, l.day
        """, self._om_demand_lines(options, calendar['past'][0], calendar['past'][-1])))
        demand = defaultdict(lambda: [0.0] * (len(starts) - 1))
        for product_id, warehouse_id, day, qty in self.env.cr.fetchall():
            demand[product_id, warehouse_id or False][bisect_right(starts, day.toordinal()) - 1] += qty
        return {key: [max(qty, 0.0) for qty in history] for key, history in demand.items()}

    @api.model
    def _om_stock_changes(self, options, date_from=None):
        """SQL of what each done move line changes in the stock of a warehouse: product_id, warehouse_id, date, qty.
        A move inside a warehouse changes nothing."""
        where = self._om_forecast_conditions(options)
        if date_from:
            where = SQL("%s AND sml.date >= %s", where, self._om_datetime_start(date_from))
        return SQL("""
            SELECT sml.product_id, side.warehouse_id, sml.date, side.sign * sml.quantity_product_uom AS qty
              FROM stock_move_line sml
              JOIN stock_location src ON src.id = sml.location_id
              JOIN stock_location dest ON dest.id = sml.location_dest_id
              JOIN product_product pp ON pp.id = sml.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
              JOIN LATERAL (VALUES (src.id, src.warehouse_id, -1), (dest.id, dest.warehouse_id, 1))
                AS side (location_id, warehouse_id, sign) ON side.location_id = ANY(%(locs)s)
             WHERE %(where)s
               AND NOT (src.usage = 'internal' AND dest.usage = 'internal'
                        AND src.warehouse_id IS NOT DISTINCT FROM dest.warehouse_id)
        """, locs=self._om_location_ids(options), where=where)

    @api.model
    def _om_first_moves(self, options):
        """{key: day of the first done move}: a product has no demand to learn from before it."""
        self.env.cr.execute(SQL("""
            SELECT c.product_id, c.warehouse_id, %s FROM (%s) c GROUP BY c.product_id, c.warehouse_id
        """, self._om_local_day(SQL("MIN(c.date)")), self._om_stock_changes(options)))
        return {(product_id, warehouse_id or False): day for product_id, warehouse_id, day in self.env.cr.fetchall()}

    @api.model
    def _om_on_hand(self, options):
        """{key: quantity on hand now}"""
        conditions = [SQL("q.location_id = ANY(%s)", self._om_location_ids(options))]
        product_ids = self._om_product_ids(options)
        if product_ids is not None:
            conditions.append(SQL("q.product_id = ANY(%s)", product_ids))
        self.env.cr.execute(SQL("""
            SELECT q.product_id, loc.warehouse_id, SUM(q.quantity)
              FROM stock_quant q
              JOIN stock_location loc ON loc.id = q.location_id
             WHERE %s
          GROUP BY q.product_id, loc.warehouse_id
        """, SQL(" AND ").join(conditions)))
        return {(product_id, warehouse_id or False): qty for product_id, warehouse_id, qty in self.env.cr.fetchall()}

    @api.model
    def _om_empty_shares(self, options, calendar, on_hand):
        """{key: [share of the days of each past period spent without stock]}, for the keys that were ever
        without. The stock of each day is the one of today less what moved since."""
        starts = [day.toordinal() for day in calendar['past']]
        self.env.cr.execute(SQL("""
            SELECT c.product_id, c.warehouse_id, %s AS day, SUM(c.qty) FROM (%s) c
          GROUP BY 1, 2, 3
          ORDER BY 3 DESC
        """, self._om_local_day(SQL("c.date")), self._om_stock_changes(options, calendar['past'][0])))
        changes = defaultdict(list)
        for product_id, warehouse_id, day, qty in self.env.cr.fetchall():
            changes[product_id, warehouse_id or False].append((day.toordinal(), qty))
        today = calendar['today'].toordinal()
        return {key: fc.empty_shares(on_hand.get(key, 0.0), changes.get(key, ()), starts, today)
                for key in changes.keys() | on_hand.keys()}

    @api.model
    def _om_planned(self, options, calendar):
        """{key: [(day, incoming, deliveries, other outgoing)]} of the moves planned and not done yet; what
        is late is expected today."""
        conditions = [
            SQL("sm.state IN %s", PLANNED_STATES),
            SQL("pt.is_storable"),
            SQL("pp.active"),
            SQL("sm.company_id = ANY(%s)", self.env.companies.ids),
        ]
        product_ids = self._om_product_ids(options)
        if product_ids is not None:
            conditions.append(SQL("sm.product_id = ANY(%s)", product_ids))
        # a move may end further than its own destination (picked to the dock, then delivered)
        self.env.cr.execute(SQL("""
            SELECT sm.product_id, side.warehouse_id, side.sign, dest.usage IN ('customer', 'production'),
                   GREATEST(%(day)s, %(today)s) AS day, SUM(sm.product_qty)
              FROM stock_move sm
              JOIN stock_location src ON src.id = sm.location_id
              JOIN stock_location dest ON dest.id = COALESCE(sm.location_final_id, sm.location_dest_id)
              JOIN product_product pp ON pp.id = sm.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
              JOIN LATERAL (VALUES (src.id, src.warehouse_id, -1), (dest.id, dest.warehouse_id, 1))
                AS side (location_id, warehouse_id, sign) ON side.location_id = ANY(%(locs)s)
             WHERE %(where)s
               AND NOT (src.usage = 'internal' AND dest.usage = 'internal'
                        AND src.warehouse_id IS NOT DISTINCT FROM dest.warehouse_id)
          GROUP BY 1, 2, 3, 4, 5
        """, day=self._om_local_day(SQL("sm.date")), today=calendar['today'],
            locs=self._om_location_ids(options), where=SQL(" AND ").join(conditions)))
        planned = defaultdict(list)
        for product_id, warehouse_id, sign, used, day, qty in self.env.cr.fetchall():
            quantities = (qty, 0.0, 0.0) if sign > 0 else (0.0, qty, 0.0) if used else (0.0, 0.0, qty)
            planned[product_id, warehouse_id or False].append((day, *quantities))
        return planned

    # ------------------------------------------------------------------
    # Reordering rules and lead times
    # ------------------------------------------------------------------

    @api.model
    def _om_rules_by_key(self, keys):
        """{key: the reordering rules of the product in the warehouse, archived ones included}"""
        rules = defaultdict(lambda: self.env['stock.warehouse.orderpoint'])
        found = self.env['stock.warehouse.orderpoint'].with_context(active_test=False).search([
            ('product_id', 'in', list({product_id for product_id, _warehouse_id in keys})),
            ('warehouse_id', 'in', list({warehouse_id for _product_id, warehouse_id in keys if warehouse_id})),
        ])
        for rule in found:
            rules[rule.product_id.id, rule.warehouse_id.id] |= rule
        return rules

    @api.model
    def _om_main_rule(self, rules, warehouse):
        """The rule of the stock location of the warehouse, the one the report compares with and sets."""
        return rules.filtered(lambda rule: rule.location_id == warehouse.lot_stock_id)[:1]

    @api.model
    def _om_stock_rules(self, product, warehouse, cache):
        """The stock rules that resupply the warehouse. They depend on the routes of the product and on the
        routes of the warehouse it can take (bought, manufactured), not on the product itself: searched
        once for all those alike."""
        rule_model = self.env['stock.rule']
        key = (warehouse.id, product.route_ids | product.categ_id.total_route_ids, warehouse.route_ids.filtered(
            lambda route: rule_model._filter_warehouse_routes(product, warehouse, route)))
        if key not in cache:
            cache[key] = product._get_rules_from_location(warehouse.lot_stock_id)
        return cache[key]

    @api.model
    def _om_lead_time(self, product, warehouse, rule, options, cache):
        """Days from the order to the stock: those of the reordering rule, else of the stock rules that
        resupply the warehouse (vendor, manufacturing, transfer), else the days of the options."""
        if not warehouse:
            return options['lead_days']
        # sudo: only for the delay, which may be that of a vendor, of a bill of materials or of another
        # company; the reordering rules read their stock rules the same way
        product, rule = product.sudo().with_company(warehouse.company_id), rule.sudo()
        values = rule._get_lead_days_values() if rule else {}
        try:
            stock_rules = rule.rule_ids if rule else self._om_stock_rules(product, warehouse.sudo(), cache)
            if not stock_rules:
                return options['lead_days']
            delays, _description = stock_rules.with_context(
                bypass_global_horizon_days=True, bypass_delay_description=True)._get_lead_days(product, **values)
        except (UserError, ValueError):
            # stock rules that go round in circles, or several vendors' rules at once
            return options['lead_days']
        # no vendor, no bill of materials, or a transfer without a delay of its own
        if any(delays.get(key) for key in UNKNOWN_DELAYS) or (
                not delays['total_delay'] and not {'buy', 'manufacture'} & set(stock_rules.mapped('action'))):
            return options['lead_days']
        return math.ceil(delays['total_delay'])

    @api.model
    def _om_round_up(self, qty, uom, rule=None):
        """A quantity to order: whole for what is counted in units (units, dozens, packs), else with the
        decimals of the quantities; then in the multiple of the reordering rule."""
        # the noise of the computation does not make one unit more
        qty = round(qty, 6)
        unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        if unit and (uom == unit or uom._has_common_reference(unit)):
            qty = float(math.ceil(qty))
        else:
            qty = uom.round(qty, rounding_method='UP')
        if rule and rule.replenishment_uom_id and qty > 0:
            qty = rule._get_multiple_rounded_qty(qty)
        return qty

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------

    @api.model
    def _om_get_rows(self, options):
        calendar = self._om_calendar(options)
        demand = self._om_past_demand(options, calendar)
        planned = self._om_planned(options, calendar)
        on_hand = self._om_on_hand(options)
        first_moves = self._om_first_moves(options)
        empty_shares = self._om_empty_shares(options, calendar, on_hand) if options['skip_stockouts'] else {}
        starts = calendar['past']
        keys = []
        for key in demand.keys() | planned.keys() | first_moves.keys():
            # what is neither used nor asked for has no demand to forecast; a product that came in since the
            # last full period is shown, as one it is too early for
            first = first_moves.get(key)
            if any(demand.get(key, ())) or any(move[2] for move in planned.get(key, ())) \
                    or (first and first >= starts[-2]):
                keys.append(key)
        keys.sort(key=lambda key: (key[0], key[1] or 0))
        products = self.env['product.product'].browse({key[0] for key in keys})
        products.fetch(['uom_id', 'categ_id', 'route_ids'])
        products_by_id = {product.id: product for product in products}
        warehouses = {w.id: w for w in self.env['stock.warehouse'].with_context(active_test=False).browse(
            {key[1] for key in keys if key[1]})}
        rules_by_key = self._om_rules_by_key(set(keys))
        rows = []
        stock_rules = {}
        for key in keys:
            product, warehouse = products_by_id[key[0]], warehouses.get(key[1])
            active_rule = self._om_main_rule(rules_by_key[key], warehouse).filtered('active')
            first = self._om_first_period(first_moves.get(key), starts)
            row = {
                'product_id': product.id,
                'warehouse_id': key[1],
                'closing': on_hand.get(key, 0.0),
                'lead_time': self._om_lead_time(product, warehouse, active_rule, options, stock_rules),
                'rule_min': active_rule.product_min_qty if active_rule else False,
                'rule_max': active_rule.product_max_qty if active_rule else False,
            }
            row.update(self._om_forecast_row(
                demand.get(key) or [0.0] * (len(starts) - 1), first, empty_shares.get(key),
                planned.get(key, ()), row, product.uom_id, active_rule, calendar, options))
            if options['only_to_order'] and not row['suggested']:
                continue
            rows.append(row)
        return rows

    @api.model
    def _om_first_period(self, first_move, starts):
        """The first period a product counts from: the first full one after its first move, or the one of the
        first move when none has passed since. The number of periods when it has no past period at all."""
        count = len(starts) - 1
        if not first_move:
            return count
        if first_move <= starts[0]:
            return 0
        if first_move >= starts[-1]:
            return count
        index = bisect_right(starts, first_move) - 1
        return index + 1 if starts[index] < first_move and index + 1 < count else index

    @api.model
    def _om_forecast_row(self, history, first, empty_share, planned, row, uom, rule, calendar, options):
        """The figures of a row: the forecast of each method, the stock it leaves, what to order."""
        now = len(history)
        window, season = options['window'], calendar['season']
        known = fc.known_periods(history, first, empty_share, options['skip_outliers'])
        skipped = fc.left_out(history, first, empty_share, options['skip_outliers'])
        tests = fc.compare_methods(history, window, season, first, empty_share, options['skip_outliers'])
        usable = [name for name in fc.METHODS if self._om_can_forecast(name, known, calendar, options)]
        if options['method'] == 'best':
            method = fc.best_method({name: test for name, test in tests.items() if name in usable})
        else:
            method = options['method'] in usable and options['method']
        method = method or 'average'

        # the periods shown, and those the lead time and the days to order for reach into
        lead, cover = row['lead_time'], options['order_days']
        today = calendar['today']
        ahead = list(calendar['ahead'])
        while ahead[-1] < today + timedelta(days=lead + cover):
            ahead.append(ahead[0] + calendar['step'] * len(ahead))

        expected = self._om_expected(method, known, ahead, calendar, options)
        shown = options['periods_ahead'] + 1
        test = tests.get(method)
        values = {
            'method_id': method if known else False,
            'used_periods': len(known),
            'short': not test,
            'average': sum(qty for _index, qty in known[-window:]) / len(known[-window:]) if known else 0.0,
            'error_sum': test['error'] if test else 0.0,
            'actual_sum': test['actual'] if test else 0.0,
            'tested': test['count'] if test else 0,
            'skipped_stockout': list(skipped.values()).count('stockout'),
            'skipped_outlier': list(skipped.values()).count('outlier'),
            'known': known,
            'tests': tests,
        }
        for index in range(1, options['past_shown'] + 1):
            if index <= now:
                values['past_%s' % index] = history[now - index]
                if skipped.get(now - index):
                    values['past_%s_tone' % index] = 'warning'

        stock = row['closing']
        for index in range(shown):
            incoming, deliveries, other = self._om_planned_between(planned, ahead[index], ahead[index + 1])
            stock += incoming - other - max(expected[index], deliveries)
            values.update({'demand_%s' % index: expected[index], 'incoming_%s' % index: incoming,
                           'outgoing_%s' % index: deliveries + other, 'stock_%s' % index: stock})

        def expected_until(days):
            """The forecast demand of the next ``days`` days."""
            total, end = 0.0, today + timedelta(days=days)
            for index, qty in enumerate(expected):
                start, stop = max(ahead[index], today), min(ahead[index + 1], end)
                if start < stop:
                    total += qty * (stop - start).days / (ahead[index + 1] - max(ahead[index], today)).days
            return total

        lead_demand, full_demand = expected_until(lead), expected_until(lead + cover)
        safety = (SERVICE_FACTORS[options['service']] * fc.deviation(test, known, window)
                  * math.sqrt(lead / calendar['days']))
        suggested = 0.0
        # what is planned for the day the order comes in counts too
        incoming, deliveries, other = self._om_planned_between(planned, today, today + timedelta(days=lead + 1))
        # the stock is under what the lead time needs: order up to the maximum
        if row['closing'] + incoming - other - max(lead_demand, deliveries) - safety < -1e-6:
            incoming, deliveries, other = self._om_planned_between(
                planned, today, today + timedelta(days=lead + cover + 1))
            suggested = max(
                max(full_demand, deliveries) + safety - (row['closing'] + incoming - other), 0.0)
        values.update({
            'safety': safety,
            'new_min': self._om_round_up(lead_demand + safety, uom),
            'new_max': self._om_round_up(full_demand + safety, uom),
            'suggested': self._om_round_up(suggested, uom, rule),
        })
        values['status_id'] = 'order' if values['suggested'] else 'enough' if known else 'new'
        return values

    @api.model
    def _om_can_forecast(self, method, known, calendar, options):
        """Whether the history is long enough for the method, for one at least of the periods shown."""
        now = len(calendar['past']) - 1
        return any(fc.forecast(method, known, now, period, options['window'], calendar['season']) is not False
                   for period in range(now, now + options['periods_ahead'] + 1))

    @api.model
    def _om_expected(self, method, known, ahead, calendar, options):
        """The demand of each period of ``ahead`` by ``method``; the average for a period whose last year is
        left out. Of the period running now, the part of the days left, today included."""
        now = len(calendar['past']) - 1
        result = []
        for period in range(now, now + len(ahead) - 1):
            qty = fc.forecast(method, known, now, period, options['window'], calendar['season'])
            if qty is False:
                qty = fc.forecast('average', known, now, period, options['window'], calendar['season']) or 0.0
            result.append(qty)
        result[0] *= (ahead[1] - calendar['today']).days / (ahead[1] - ahead[0]).days
        return result

    @api.model
    def _om_planned_between(self, planned, start, end):
        """(incoming, deliveries, other outgoing) planned from a day to the one before ``end``."""
        moves = [move for move in planned if start <= move[0] < end]
        return tuple(sum(move[index] for move in moves) for index in (1, 2, 3))

    # ------------------------------------------------------------------
    # Columns and lines
    # ------------------------------------------------------------------

    @api.model
    def _om_dimensions(self):
        dimensions = super()._om_dimensions()
        dimensions['status'] = {
            'label': self.env._("Status"),
            'icon': 'show_chart',
            'selection': {
                'order': self.env._("To order"),
                'enough': self.env._("Enough stock"),
                'new': self.env._("No full period to learn from yet"),
            },
        }
        return dimensions

    @api.model
    def _om_get_columns(self, options):
        calendar = self._om_calendar(options)
        past_group = self.env._("Past Demand")
        columns = [{
            'key': 'past_%s' % index, 'label': self._om_period_name(calendar['past'][-1 - index], options),
            'type': 'float', 'aggregate': 'sum', 'group': past_group, 'drill': True,
            'help': self.env._("Delivered to customers and consumed in production, less customer returns. "
                               "Highlighted: left out of the forecast (Options). Click for the moves."),
        } for index in range(min(options['past_shown'], len(calendar['past']) - 1), 0, -1)]
        columns += [
            {'key': 'average', 'label': self.env._("Average"), 'type': 'float', 'aggregate': 'sum',
             'visible': False, 'help': self.env._("Average demand of the last periods counted.")},
            {'key': 'method', 'label': self.env._("Method"), 'type': 'char',
             'help': self.env._("Best for each product: the one with the smallest error on the last periods, each "
                                "forecast from the periods before it only.")},
            {'key': 'error', 'label': self.env._("Forecast Error"), 'type': 'percent',
             'help': self.env._("On the last periods (6 at most), each forecast from the periods before it only: "
                                "sum of the differences / sum of what was used.")},
            {'key': 'error_qty', 'label': self.env._("Error per Period"), 'type': 'float', 'visible': False,
             'help': self.env._("Average difference between the forecast and what was used in a period tested.")},
            {'key': 'used_periods', 'label': self.env._("Periods Counted"), 'type': 'int', 'visible': False},
            {'key': 'closing', 'label': self.env._("On Hand"), 'type': 'float', 'aggregate': 'sum'},
        ]
        formulas = self._om_formulas()
        columns += [
            {'key': 'suggested', 'label': self.env._("Suggested Order"), 'type': 'float', 'aggregate': 'sum',
             'optional': False, 'help': formulas[3]},
            {'key': 'lead_time', 'label': self.env._("Lead Time"), 'type': 'days',
             'help': self.env._("Days from the order to the stock, of the reordering rule, the vendor, the "
                                "manufacturing or the transfer; the days of the options when unknown.")},
            {'key': 'safety', 'label': self.env._("Safety Stock"), 'type': 'float', 'aggregate': 'sum',
             'help': formulas[1]},
            {'key': 'rule_min', 'label': self.env._("Rule Minimum"), 'type': 'float', 'aggregate': 'sum',
             'visible': False, 'help': self.env._("Minimum of the reordering rule now.")},
            {'key': 'rule_max', 'label': self.env._("Rule Maximum"), 'type': 'float', 'aggregate': 'sum',
             'visible': False, 'help': self.env._("Maximum of the reordering rule now.")},
            {'key': 'new_min', 'label': self.env._("Suggested Minimum"), 'type': 'float', 'aggregate': 'sum',
             'visible': False, 'help': formulas[2]},
            {'key': 'new_max', 'label': self.env._("Suggested Maximum"), 'type': 'float', 'aggregate': 'sum',
             'visible': False, 'help': formulas[2]},
        ]
        for index in range(options['periods_ahead'] + 1):
            group = self._om_period_name(calendar['ahead'][index], options)
            if not index:
                group = self.env._("Rest of %s", group)
            columns += [
                {'key': 'demand_%s' % index, 'label': self.env._("Demand"), 'type': 'float', 'aggregate': 'sum',
                 'group': group, 'help': self.env._("Forecast demand of the period.")},
                {'key': 'incoming_%s' % index, 'label': self.env._("Incoming"), 'type': 'float',
                 'aggregate': 'sum', 'group': group, 'visible': False,
                 'help': self.env._("Receipts and transfers planned into the warehouse, not done yet.")},
                {'key': 'outgoing_%s' % index, 'label': self.env._("Outgoing"), 'type': 'float',
                 'aggregate': 'sum', 'group': group, 'visible': False,
                 'help': self.env._("Deliveries, consumption and transfers planned out of the warehouse, "
                                    "not done yet.")},
                {'key': 'stock_%s' % index, 'label': self.env._("Stock"), 'type': 'float', 'aggregate': 'sum',
                 'group': group,
                 'help': self.env._("Projected at the end of the period: stock before + incoming - demand (or the "
                                    "confirmed deliveries when they are more) - other planned transfers out.")},
            ]
        columns.append({'key': 'uom', 'label': self.env._("Unit"), 'type': 'char'})
        return columns

    @api.model
    def _om_columns(self, options):
        columns = super()._om_columns(options)
        for column in columns:
            # a method that expects nothing, or that made no error, says so on its line
            if column['key'].startswith(('demand_', 'error')):
                column['blank_zero'] = False
        return columns

    @api.model
    def _om_filter_rows(self, rows, options, columns):
        if options['kpi_filter']:
            rows = self._om_kpi_filter_rows(rows, options['kpi_filter'], options)
        return rows

    @api.model
    def _om_finalize_node(self, node, options):
        result = super()._om_finalize_node(node, options)
        rows, values = node['rows'], node['values']
        actual, count = sum(r['actual_sum'] for r in rows), sum(r['tested'] for r in rows)
        error = sum(r['error_sum'] for r in rows)
        values['error'] = error / actual * 100 if actual else False
        values['error_qty'] = error / count if count else False
        methods = {r['method_id'] for r in rows}
        if node.get('dim') == 'product' and len(rows) > 1 and any(methods):
            values['method'] = (self.env._("Several") if len(methods) > 1
                                else self._om_method_labels()[rows[0]['method_id']])
        if len(rows) == 1:
            row = rows[0]
            values['lead_time'] = row['lead_time']
            values['used_periods'] = row['used_periods']
            if row['method_id']:
                values['method'] = self._om_method_labels()[row['method_id']]
                if row['short']:
                    values['method'] = self.env._("%s (short history)", values['method'])
                for index in range(1, options['past_shown'] + 1):
                    values['past_%s_tone' % index] = row.get('past_%s_tone' % index)
        for index in range(options['periods_ahead'] + 1):
            if any(row['stock_%s' % index] < -1e-6 for row in rows):
                values['stock_%s_tone' % index] = 'danger'
        return result

    @api.model
    def _om_node_line(self, node, options):
        line = super()._om_node_line(node, options)
        if node['leaf']:
            line['drill'] = True
            line['drill_label'] = self.env._("Past demand: the moves")
            if self._om_can_set_rules() and any(row['warehouse_id'] for row in node['rows']):
                line['actions'] = [{'key': 'set_rules', 'label': self.env._("Set Reordering Rule"),
                                    'icon': 'add_shopping_cart'}]
        return line

    @api.model
    def _om_detail_lines(self, node, options):
        """Every method side by side: what it expects, and its error on the last periods."""
        labels = self._om_method_labels()
        names = self._om_names('warehouse', [row['warehouse_id'] for row in node['rows'] if row['warehouse_id']])
        calendar = self._om_calendar(options)
        lines = []
        for row in node['rows']:
            for method in fc.METHODS:
                if not self._om_can_forecast(method, row['known'], calendar, options):
                    continue
                expected = self._om_expected(method, row['known'], calendar['ahead'], calendar, options)
                values = {'demand_%s' % index: qty for index, qty in enumerate(expected)}
                values['method'] = self.env._("Used") if method == row['method_id'] else ''
                test = row['tests'].get(method)
                if test:
                    values['error'] = test['error'] / test['actual'] * 100 if test['actual'] else False
                    values['error_qty'] = test['error'] / test['count']
                name = labels[method]
                if len(node['rows']) > 1:
                    name = '%s: %s' % (names.get(row['warehouse_id'], self._om_empty_name('warehouse')), name)
                lines.append(self._om_detail_line(node, len(lines), name, values))
        return lines

    @api.model
    def _om_link_targets(self):
        labels = {
            'stock_card': self.env._("Open Stock Card"),
            'stockout': self.env._("Open Stock-out Forecast"),
            'reorder': self.env._("Open Reorder Report"),
        }
        return list(labels.items())

    @api.model
    def _om_node_links(self, node, options):
        # the report has no dates: the others open on the last twelve months
        today = fields.Date.context_today(self)
        stock_card = self._om_report('stock_card')._name
        links = super()._om_node_links(node, options)
        for link in links:
            if link['model'] == stock_card:
                link['options'].update(date_preset='custom', date_to=fields.Date.to_string(today),
                                       date_from=fields.Date.to_string(today - relativedelta(years=1)))
            else:
                for key in ('date_preset', 'date_from', 'date_to'):
                    link['options'].pop(key)
        return links

    # ------------------------------------------------------------------
    # The moves behind the past demand
    # ------------------------------------------------------------------

    @api.model
    def _om_demand_action(self, options, line_id, date_from, date_to):
        """The moves that made the demand of a line from a day to the one before ``date_to``."""
        node = self._om_find_node(self._om_compute_cached(options)['tree'], line_id)
        if not node:
            return False
        keys = {(row['product_id'], row['warehouse_id']) for row in node['rows']}
        scope = {**options, 'product_ids': list({product_id for product_id, _warehouse_id in keys}),
                 'category_ids': []}
        self.env.cr.execute(SQL("SELECT l.id, l.product_id, l.warehouse_id FROM (%s) l",
                                self._om_demand_lines(scope, date_from, date_to)))
        ids = [line_id for line_id, product_id, warehouse_id in self.env.cr.fetchall()
               if (product_id, warehouse_id or False) in keys]
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Past Demand"),
            'res_model': 'stock.move.line',
            'views': [(self.env.ref('stock.view_move_line_tree').id, 'list'), (False, 'form')],
            'domain': [('id', 'in', ids)],
            'context': {'create': False, 'delete': False},
        }

    @api.model
    def _om_line_action(self, options, line_id):
        past = self._om_calendar(options)['past']
        return self._om_demand_action(options, line_id, past[0], past[-1])

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        past = self._om_calendar(options)['past']
        index = int(column_key.rpartition('_')[2])
        return self._om_demand_action(options, line_id, past[-1 - index], past[-index])

    # ------------------------------------------------------------------
    # Key figures and chart
    # ------------------------------------------------------------------

    @api.model
    def _om_get_kpis(self, data, options):
        rows = data['all_rows']
        order = {row['product_id'] for row in rows if row['status_id'] == 'order'}
        short = {row['product_id'] for row in rows if row['short']}
        values = data['total']['values']
        error = values.get('error')
        return [
            {'key': 'order', 'label': self.env._("Products to order"), 'value': len(order), 'type': 'int',
             'icon': 'add_shopping_cart', 'tone': 'warning' if order else 'success', 'filter': 'order'},
            {'key': 'demand', 'label': self.env._("Units expected to be used"), 'type': 'float',
             'value': sum(values.get('demand_%s' % index) or 0.0 for index in range(options['periods_ahead'] + 1)),
             'icon': 'north_east'},
            {'key': 'error', 'label': self.env._("Forecast error"), 'value': error, 'type': 'percent',
             'icon': 'speed', 'tone': 'neutral' if error is False else 'success' if error <= 20
             else 'warning' if error <= 50 else 'danger'},
            {'key': 'short', 'label': self.env._("History too short to test"), 'value': len(short), 'type': 'int',
             'icon': 'hourglass_empty', 'filter': 'short'},
        ]

    @api.model
    def _om_kpi_filter_rows(self, rows, kpi, options):
        if kpi == 'order':
            return [row for row in rows if row['status_id'] == 'order']
        if kpi == 'short':
            return [row for row in rows if row['short']]
        return rows

    @api.model
    def _om_get_chart(self, data, options):
        """The demand of the past periods shown and of those to come."""
        values = data['total']['values']
        calendar = self._om_calendar(options)
        items = [{
            'key': 'past_%s' % index, 'label': self._om_period_name(calendar['past'][-1 - index], options),
            'value': values.get('past_%s' % index) or 0.0, 'tone': 'neutral',
        } for index in range(min(options['past_shown'], len(calendar['past']) - 1), 0, -1)]
        for index in range(options['periods_ahead'] + 1):
            name = self._om_period_name(calendar['ahead'][index], options)
            items.append({
                'key': 'demand_%s' % index,
                'label': self.env._("%s, forecast", name) if index else self.env._("Rest of %s, forecast", name),
                'value': values.get('demand_%s' % index) or 0.0, 'tone': 'info',
            })
        if not any(item['value'] for item in items):
            return None
        return {'type': 'bar', 'title': self.env._("Demand: past and forecast"), 'value_type': 'float',
                'items': items}

    # ------------------------------------------------------------------
    # Reordering rules
    # ------------------------------------------------------------------

    @api.model
    def _om_can_set_rules(self):
        rules = self.env['stock.warehouse.orderpoint']
        return rules.has_access('create') and rules.has_access('write')

    @api.model
    def _om_report_buttons(self, options):
        if not self._om_can_set_rules():
            return []
        return [{'key': 'set_rules', 'label': self.env._("Set Reordering Rules"),
                 'help': self.env._("Compare the minimum and maximum of the reordering rules with the forecast, "
                                    "then choose what to change.")}]

    @api.model
    def _om_report_button_action(self, options, key):
        data = self._om_compute_cached(options)
        return self._om_rules_action(self._om_leaf_rows(data['tree']))

    @api.model
    def _om_leaf_rows(self, nodes):
        """The rows of the lines shown: a search leaves lines out of a group, whose rows are still all there."""
        rows = []
        for node in nodes:
            rows += self._om_leaf_rows(node['children']) if node['children'] else node['rows']
        return rows

    @api.model
    def _om_line_button(self, options, line_id, key):
        if key != 'set_rules':
            return False
        node = self._om_find_node(self._om_compute_cached(options)['tree'], line_id)
        return self._om_rules_action(node['rows']) if node else False

    @api.model
    def _om_rules_action(self, rows):
        """The dialog that shows the old and the new quantities of the rules, and sets them when told to."""
        return self.env['om.inventory.forecast.rules']._om_open(rows, self._om_formulas()[1:3])
