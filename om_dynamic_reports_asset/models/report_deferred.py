from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools.misc import format_date

from odoo.addons.om_account_asset.models.account_asset import BOARD_ENTRY_TYPES
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# periods in a schedule at most before months become quarters, then quarters years
MAX_MONTHS = 24
MAX_QUARTERS = 24
# the accounts of a prepaid expense: what is paid in advance, not a fixed asset
PREPAID_ACCOUNT_TYPES = ('asset_prepayments', 'asset_current')


class OmDynamicReportDeferred(models.AbstractModel):
    """Recognition schedule of deferrals: per deferral (an asset of Assets
    Management), what it recognizes before the period, in each month (quarter,
    year) of the period, and later; by category.

    The amounts are those of the board entries of the assets: posted ones,
    and the planned ones still in draft unless only the posted recognitions
    are asked for.
    """
    _name = 'om.dynamic.report.deferred'
    _inherit = 'om.dynamic.report'
    _odr_ledger = False
    _description = 'Dynamic Deferral Schedule'

    _report_section = 'ledgers'
    _report_group = 'account.group_account_readonly,account.group_account_manager'

    @api.model
    def _om_name_label(self, options):
        return self.env._("Deferral")

    @api.model
    def _odr_category_domain(self):
        return []

    @api.model
    def _om_filters(self):
        return [
            {'key': 'category_ids', 'label': self.env._("Categories"), 'model': 'account.asset.category',
             'icon': 'category', 'domain': self._odr_category_domain()},
            *self._odr_filters('partner_ids'),
        ]

    @api.model
    def _om_choices(self):
        return [{'key': 'recognition', 'label': self.env._("Recognitions"), 'icon': 'event_repeat', 'menu': 'bar',
                 'default': 'all', 'choices': [['all', self.env._("Posted and planned")],
                                               ['posted', self.env._("Posted only")]]}]

    # ------------------------------------------------------------------
    # Periods and columns
    # ------------------------------------------------------------------

    @api.model
    def _odr_buckets(self, options):
        """[(key, label, start, end)] of the periods of the schedule: months, or quarters, or years."""
        start, end = fields.Date.to_date(options['date_from']), fields.Date.to_date(options['date_to'])
        months = (end.year - start.year) * 12 + end.month - start.month + 1
        step = 1 if months <= MAX_MONTHS else 3 if months <= MAX_QUARTERS * 3 else 12
        buckets = []
        cursor = start
        while cursor <= end:
            stop = min(cursor + relativedelta(months=step, days=-1), end)
            if step == 1:
                label = format_date(self.env, cursor, date_format='MMM yyyy')
            elif step == 3:
                label = 'Q%s %s' % ((cursor.month - 1) // 3 + 1, cursor.year)
            else:
                label = str(cursor.year)
            buckets.append(('p_%s' % cursor.strftime('%Y%m%d'), label, cursor, stop))
            cursor = stop + relativedelta(days=1)
        return buckets

    @api.model
    def _om_get_columns(self, options):
        columns = [
            {'key': 'start', 'label': self.env._("Start"), 'type': 'date'},
            {'key': 'total', 'label': self.env._("Total"), 'type': 'monetary', 'optional': False},
            {'key': 'before', 'label': self.env._("Before"), 'type': 'monetary', 'drill': True,
             'help': self.env._("Recognized before the period.")},
        ]
        for key, label, _start, _stop in self._odr_buckets(options):
            columns.append({'key': key, 'label': label, 'type': 'monetary', 'drill': True,
                            'group': self._om_period_label(options)})
        columns.append({'key': 'later', 'label': self.env._("Later"), 'type': 'monetary', 'drill': True,
                        'help': self.env._("Still to recognize after the period.")})
        return columns

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------

    @api.model
    def _odr_assets(self, options):
        domain = [('company_id', 'in', self._odr_company_ids()), ('state', 'in', ('open', 'paused', 'close')),
                  ('category_id', 'in', self.env['account.asset.category'].search(self._odr_category_domain()).ids)]
        if options['category_ids']:
            domain.append(('category_id', 'in', options['category_ids']))
        if options['partner_ids']:
            domain.append(('partner_id', 'in', options['partner_ids']))
        return self.env['account.asset.asset'].search(domain, order='date, id')

    @api.model
    def _odr_board_moves(self, assets, options):
        domain = [('depreciation_asset_id', 'in', assets.ids), ('asset_entry_type', 'in', BOARD_ENTRY_TYPES)]
        domain.append(('state', '=', 'posted') if options['recognition'] == 'posted'
                      else ('state', 'in', ('draft', 'posted')))
        return self.env['account.move'].search(domain, order='date, id')

    @api.model
    def _odr_bucket_of(self, day, options, buckets):
        if day < fields.Date.to_date(options['date_from']):
            return 'before'
        if day > fields.Date.to_date(options['date_to']):
            return 'later'
        return next(key for key, _label, start, stop in buckets if start <= day <= stop)

    @api.model
    def _odr_asset_amount(self, amount, asset):
        """An amount of an asset, in its currency, in the currency of the report."""
        currency = self._om_currency()
        if asset.currency_id == currency:
            return amount
        date = self.env.context.get('odr_rate_date') or fields.Date.context_today(self)
        return asset.currency_id._convert(amount, currency, self.env.company, date, round=False)

    @api.model
    def _odr_tree(self, options):
        buckets = self._odr_buckets(options)
        keys = ['total', 'before'] + [key for key, *_rest in buckets] + ['later']
        assets = self._odr_assets(options)
        values = {asset.id: dict.fromkeys(keys, 0.0) for asset in assets}
        for asset in assets:
            # recognized before the board was kept in Odoo (an imported deferral)
            opening = self._odr_asset_amount(asset.opening_depreciation, asset)
            values[asset.id]['before'] += opening
            values[asset.id]['total'] += opening
        for move in self._odr_board_moves(assets, options):
            amount = self._odr_asset_amount(move.asset_depreciation_amount, move.depreciation_asset_id)
            row = values[move.depreciation_asset_id.id]
            row[self._odr_bucket_of(move.date, options, buckets)] += amount
            row['total'] += amount
        currency = self._om_currency()
        by_category = defaultdict(list)
        for asset in assets:
            if not currency.is_zero(values[asset.id]['total']):
                by_category[asset.category_id].append(asset)
        nodes = []
        total = dict.fromkeys(keys, 0.0)
        for category in sorted(by_category, key=lambda c: (c.name or '').casefold()):
            category_id = 'category-%s' % category.id
            children = []
            category_values = dict.fromkeys(keys, 0.0)
            for asset in by_category[category]:
                row = values[asset.id]
                for key in keys:
                    category_values[key] += row[key]
                asset_id = '%s|asset-%s' % (category_id, asset.id)
                name = '%s (%s)' % (asset.name, asset.partner_id.display_name) if asset.partner_id else asset.name
                children.append(self._odr_node(asset_id, name, self._om_line(
                    asset_id, name, {**row, 'start': fields.Date.to_string(asset.date)}, parent_id=category_id,
                    level=1, kind='leaf', open_record=('account.asset.asset', asset.id), drill=True,
                    drill_label=self.env._("Recognition entries"))))
            for key in keys:
                total[key] += category_values[key]
            nodes.append(self._odr_node(category_id, category.name, self._om_line(
                category_id, category.name, category_values, kind='group', has_children=True,
                count=len(children), unfolded=True), children))
        return nodes, total if nodes else False

    # ------------------------------------------------------------------
    # Drill-down
    # ------------------------------------------------------------------

    @api.model
    def _odr_recognition_action(self, options, line_id, column_key=None):
        asset_id = self._odr_line_id_part(line_id, 'asset')
        if not asset_id:
            return False
        asset = self.env['account.asset.asset'].browse(asset_id)
        domain = [('depreciation_asset_id', '=', asset_id), ('asset_entry_type', 'in', BOARD_ENTRY_TYPES)]
        domain.append(('state', '=', 'posted') if options['recognition'] == 'posted'
                      else ('state', 'in', ('draft', 'posted')))
        if column_key == 'before':
            domain.append(('date', '<', options['date_from']))
        elif column_key == 'later':
            domain.append(('date', '>', options['date_to']))
        elif column_key:
            bucket = next((b for b in self._odr_buckets(options) if b[0] == column_key), None)
            if not bucket:
                return False
            domain += [('date', '>=', bucket[2]), ('date', '<=', bucket[3])]
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Recognitions of %s", asset.name),
            'res_model': 'account.move',
            'views': [(False, 'list'), (False, 'form')],
            'domain': domain,
            'context': {'create': False},
            'target': 'current',
        }

    @api.model
    def _om_line_action(self, options, line_id):
        return self._odr_recognition_action(options, line_id)

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        return self._odr_recognition_action(options, line_id, column_key)


class OmDynamicReportDeferredRevenue(models.AbstractModel):
    _name = 'om.dynamic.report.deferred.revenue'
    _inherit = 'om.dynamic.report.deferred'
    _description = 'Dynamic Deferred Revenue'

    _report_name = 'Deferred Revenue'
    _report_description = _lt("Revenue invoiced in advance, recognized month by month.")
    _report_sequence = 50
    _report_icon = 'event_upcoming'

    @api.model
    def _om_report_title(self):
        return self.env._("Deferred Revenue")

    @api.model
    def _odr_category_domain(self):
        return [('type', '=', 'sale')]


class OmDynamicReportDeferredExpense(models.AbstractModel):
    """Prepaid expenses: the purchase deferrals of Assets Management kept on a
    prepayment or current asset account, not the fixed assets."""
    _name = 'om.dynamic.report.deferred.expense'
    _inherit = 'om.dynamic.report.deferred'
    _description = 'Dynamic Deferred Expense'

    _report_name = 'Deferred Expense'
    _report_description = _lt("Expenses paid in advance, recognized month by month.")
    _report_sequence = 51
    _report_icon = 'event_available'

    @api.model
    def _om_report_title(self):
        return self.env._("Deferred Expense")

    @api.model
    def _odr_category_domain(self):
        return [('type', '=', 'purchase'), ('account_asset_id.account_type', 'in', PREPAID_ACCOUNT_TYPES)]


class OmDynamicReportDepreciation(models.AbstractModel):
    """Depreciation Schedule: per fixed asset, by category, its gross value and
    its accumulated depreciation at the start of the period, what the period
    added and removed, and both at its end with the net book value.

    The figures are those of the boards of Assets Management: the
    depreciation entries, the partial disposals with the gross value and the
    depreciation they removed, a sale or disposal removing what was left.
    """
    _name = 'om.dynamic.report.depreciation'
    _inherit = 'om.dynamic.report.deferred'
    _description = 'Dynamic Depreciation Schedule'

    _report_name = 'Depreciation Schedule'
    _report_description = _lt("Gross value, depreciation and net book value of every fixed asset.")
    _report_sequence = 52
    _report_icon = 'precision_manufacturing'

    @api.model
    def _om_report_title(self):
        return self.env._("Depreciation Schedule")

    @api.model
    def _om_name_label(self, options):
        return self.env._("Asset")

    @api.model
    def _odr_category_domain(self):
        # the fixed assets: the prepaid expenses are in the Deferred Expense
        return [('type', '=', 'purchase'), ('account_asset_id.account_type', 'not in', PREPAID_ACCOUNT_TYPES)]

    @api.model
    def _om_choices(self):
        groupings = [['category', self.env._("By category")], ['account', self.env._("By asset account")],
                     ['group', self.env._("By asset group")]]
        if self.env.user.has_group('analytic.group_analytic_accounting'):
            groupings.append(['analytic', self.env._("By analytic account")])
        return [
            {'key': 'recognition', 'label': self.env._("Depreciations"), 'icon': 'event_repeat',
             'menu': 'bar', 'default': 'posted', 'choices': [['posted', self.env._("Posted only")],
                                                             ['all', self.env._("Posted and planned")]]},
            {'key': 'grouping', 'label': self.env._("Group"), 'icon': 'account_tree', 'menu': 'bar',
             'default': 'category', 'choices': groupings},
        ]

    @api.model
    def _odr_asset_group(self, asset, options):
        """(key, name) of the line an asset is shown under, by the grouping of the options; the analytic account
        is the one of the asset, or the largest of its analytic distribution."""
        grouping = options.get('grouping') or 'category'
        if grouping == 'account':
            record = asset.account_asset_id
        elif grouping == 'group':
            record = asset.group_id
        elif grouping == 'analytic':
            record = asset.account_analytic_id
            if not record and asset.analytic_distribution:
                shares = {}
                for key, share in asset.analytic_distribution.items():
                    for account_id in str(key).split(','):
                        if account_id.isdigit():
                            shares[int(account_id)] = shares.get(int(account_id), 0.0) + share
                if shares:
                    record = self.env['account.analytic.account'].browse(max(shares, key=shares.get)).exists()
        else:
            record = asset.category_id
        if not record:
            return ('none', self.env._("Without asset group") if grouping == 'group'
                    else self.env._("Without analytic account"))
        return ('%s-%s' % (grouping, record.id), record.display_name)

    @api.model
    def _om_get_columns(self, options):
        gross, depreciation = self.env._("Gross Value"), self.env._("Depreciation")
        return [
            {'key': 'start', 'label': self.env._("Acquired"), 'type': 'date'},
            {'key': 'gross_opening', 'label': self.env._("Opening"), 'type': 'monetary', 'group': gross},
            {'key': 'gross_additions', 'label': self.env._("Additions"), 'type': 'monetary', 'group': gross},
            {'key': 'gross_disposals', 'label': self.env._("Disposals"), 'type': 'monetary', 'group': gross},
            {'key': 'gross_closing', 'label': self.env._("Closing"), 'type': 'monetary', 'group': gross},
            {'key': 'dep_opening', 'label': self.env._("Opening"), 'type': 'monetary', 'group': depreciation,
             'drill': True},
            {'key': 'dep_period', 'label': self.env._("Period"), 'type': 'monetary', 'group': depreciation,
             'drill': True},
            {'key': 'dep_disposals', 'label': self.env._("Disposals"), 'type': 'monetary', 'group': depreciation,
             'drill': True},
            {'key': 'dep_closing', 'label': self.env._("Closing"), 'type': 'monetary', 'group': depreciation,
             'drill': True},
            {'key': 'book_value', 'label': self.env._("Net Book Value"), 'type': 'monetary', 'optional': False},
        ]

    @api.model
    def _odr_asset_figures(self, asset, moves, date_from, date_to):
        """The columns of an asset over the period, in the currency of the asset."""
        partials = moves.filtered(lambda m: m.asset_entry_type == 'partial_disposal')
        # the value increases booked on the asset itself add to the gross value on their date
        increases = asset._get_own_increase_moves().filtered(lambda m: m.state == 'posted')
        increase_amounts = [(asset._get_increase_amount(move), move.date) for move in increases]
        gross = asset.value + sum(partials.mapped('asset_disposed_value')) - sum(
            amount for amount, _day in increase_amounts)
        opening_depreciation = asset.opening_depreciation + sum(partials.mapped('asset_disposed_opening'))
        acquired = asset.date
        disposed = asset.disposal_date if asset.state == 'close' and asset.disposal_date else False

        def accumulated(day):
            """Depreciation accumulated at the end of ``day``, before a full disposal on it."""
            if acquired > day:
                return 0.0
            total = opening_depreciation
            for move in moves.filtered(lambda m: m.date <= day):
                total += move.asset_depreciation_amount
                if move.asset_entry_type == 'partial_disposal':
                    total -= move.asset_disposed_opening
            return total

        def gross_at(day):
            if acquired > day:
                return 0.0
            return gross + sum(amount for amount, increase_day in increase_amounts if increase_day <= day) - sum(
                partials.filtered(lambda m: m.date <= day).mapped('asset_disposed_value'))

        day_before = date_from - timedelta(days=1)
        gone_before = disposed and disposed < date_from
        values = {
            'gross_opening': 0.0 if gone_before else gross_at(day_before),
            'gross_additions': (gross if date_from <= acquired <= date_to else 0.0) + sum(
                amount for amount, day in increase_amounts if date_from <= day <= date_to),
            'dep_opening': 0.0 if gone_before else accumulated(day_before),
            # the depreciation booked before the asset came into Odoo counts in the period it was acquired in
            'dep_period': sum(moves.filtered(
                lambda m: date_from <= m.date <= date_to and m.asset_entry_type != 'partial_disposal'
            ).mapped('asset_depreciation_amount')) + (opening_depreciation if date_from <= acquired <= date_to
                                                       else 0.0),
        }
        in_period = partials.filtered(lambda m: date_from <= m.date <= date_to)
        values['gross_disposals'] = sum(in_period.mapped('asset_disposed_value'))
        values['dep_disposals'] = sum(in_period.mapped('asset_disposed_opening')) - sum(
            in_period.mapped('asset_depreciation_amount'))
        if disposed and date_from <= disposed <= date_to:
            values['gross_disposals'] += gross_at(disposed)
            values['dep_disposals'] += accumulated(disposed)
        values['gross_closing'] = values['gross_opening'] + values['gross_additions'] - values['gross_disposals']
        values['dep_closing'] = values['dep_opening'] + values['dep_period'] - values['dep_disposals']
        values['book_value'] = values['gross_closing'] - values['dep_closing']
        return values

    @api.model
    def _odr_tree(self, options):
        date_from, date_to = fields.Date.to_date(options['date_from']), fields.Date.to_date(options['date_to'])
        assets = self._odr_assets(options).filtered(lambda a: a.date <= date_to)
        moves = self._odr_board_moves(assets, options)
        moves_by_asset = {asset.id: moves.filtered(lambda m, a=asset: m.depreciation_asset_id == a)
                          for asset in assets}
        keys = [key for key in ('gross_opening', 'gross_additions', 'gross_disposals', 'gross_closing',
                                'dep_opening', 'dep_period', 'dep_disposals', 'dep_closing', 'book_value')]
        currency = self._om_currency()
        by_group = defaultdict(list)
        names = {}
        for asset in assets:
            values = self._odr_asset_figures(asset, moves_by_asset[asset.id], date_from, date_to)
            values = {key: self._odr_asset_amount(value, asset) for key, value in values.items()}
            if not all(currency.is_zero(values[key]) for key in keys):
                group_key, names[group_key] = self._odr_asset_group(asset, options)
                by_group[group_key].append((asset, values))
        nodes = []
        total = dict.fromkeys(keys, 0.0)
        # the assets without a group or an analytic account come last
        for group_key in sorted(by_group, key=lambda key: (key == 'none', names[key].casefold())):
            category_id = 'category-%s' % group_key
            category_values = dict.fromkeys(keys, 0.0)
            children = []
            for asset, values in by_group[group_key]:
                for key in keys:
                    category_values[key] += values[key]
                asset_id = '%s|asset-%s' % (category_id, asset.id)
                children.append(self._odr_node(asset_id, asset.name, self._om_line(
                    asset_id, asset.name, {**values, 'start': fields.Date.to_string(asset.date)},
                    parent_id=category_id, level=1, kind='leaf', open_record=('account.asset.asset', asset.id),
                    drill=True, drill_label=self.env._("Depreciation entries"))))
            for key in keys:
                total[key] += category_values[key]
            nodes.append(self._odr_node(category_id, names[group_key], self._om_line(
                category_id, names[group_key], category_values, kind='group', has_children=True,
                count=len(children), unfolded=True), children))
        return nodes, total if nodes else False

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        """The depreciation entries of a figure: before the period, in it, up to its end."""
        asset_id = self._odr_line_id_part(line_id, 'asset')
        if not asset_id:
            return False
        asset = self.env['account.asset.asset'].browse(asset_id)
        domain = [('depreciation_asset_id', '=', asset_id), ('asset_entry_type', 'in', BOARD_ENTRY_TYPES)]
        domain.append(('state', '=', 'posted') if options['recognition'] == 'posted'
                      else ('state', 'in', ('draft', 'posted')))
        if column_key == 'dep_opening':
            domain.append(('date', '<', options['date_from']))
        elif column_key == 'dep_period':
            domain += [('date', '>=', options['date_from']), ('date', '<=', options['date_to']),
                       ('asset_entry_type', '!=', 'partial_disposal')]
        elif column_key == 'dep_disposals':
            domain = [('depreciation_asset_id', '=', asset_id), ('date', '>=', options['date_from']),
                      ('date', '<=', options['date_to']),
                      ('asset_entry_type', 'in', ('partial_disposal', 'disposal', 'sale'))]
        else:
            domain.append(('date', '<=', options['date_to']))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Depreciations of %s", asset.name),
            'res_model': 'account.move',
            'views': [(False, 'list'), (False, 'form')],
            'domain': domain,
            'context': {'create': False},
            'target': 'current',
        }

    @api.model
    def _om_line_action(self, options, line_id):
        return self._om_cell_action(options, line_id, 'dep_closing')
