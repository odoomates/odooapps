from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.misc import format_date
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_report_engine.models.report import PAGE_SIZE

_lt = LazyTranslate(__name__)

# what is summed on the revenues less the expenses; the other columns have no meaning there
NET_KEYS = ('planned', 'theoretical', 'actual')


class OmDynamicReportBudget(models.AbstractModel):
    """Budget: what the budget lines plan, what they plan to date, what was
    booked and what is left, the revenues and the expenses apart, grouped by
    budget, budgetary position, analytic account or period; the last level
    unfolds into the journal items.

    The figures are those of the budget lines, read from them. A line counts
    with its whole amounts when its own period meets the one of the report.
    """
    _name = 'om.dynamic.report.budget'
    _inherit = 'om.dynamic.report'
    _odr_ledger = False
    _description = 'Dynamic Budget Report'

    _report_name = 'Budget'
    _report_description = _lt("Planned against actual, by budget, budgetary position, analytic account or period.")
    _report_section = 'statements'
    _report_sequence = 4
    _report_icon = 'savings'
    _report_group = 'account.group_account_readonly,account.group_account_user,account.group_account_manager'
    _report_group_by = ('budget', 'position', 'analytic', 'period')
    _report_default_group_by = ('budget', 'position')
    _report_has_details = True
    _report_expand_default = True
    _report_compare_keys = ('planned', 'actual')

    @api.model
    def _om_report_title(self):
        return self.env._("Budget")

    # ------------------------------------------------------------------
    # Options and columns
    # ------------------------------------------------------------------

    @api.model
    def _om_dimensions(self):
        return {
            'type': {'label': self.env._("Type"),
                     'selection': {'revenue': self.env._("Revenues"), 'expense': self.env._("Expenses")}},
            'budget': {'label': self.env._("Budget"), 'model': 'account.budget', 'icon': 'savings'},
            'position': {'label': self.env._("Budgetary Position"), 'model': 'account.budget.position',
                         'icon': 'category'},
            'analytic': {'label': self.env._("Analytic Account"), 'model': 'account.analytic.account',
                         'icon': 'donut_small'},
            'period': {'label': self.env._("Period"), 'icon': 'calendar_month'},
        }

    @api.model
    def _om_empty_name(self, dim):
        return {
            'position': self.env._("No budgetary position"),
            'analytic': self.env._("No analytic account"),
        }.get(dim, super()._om_empty_name(dim))

    @api.model
    def _om_filters(self):
        companies = self._odr_company_ids()
        return [
            {'key': 'budget_ids', 'label': self.env._("Budgets"), 'model': 'account.budget', 'icon': 'savings',
             'domain': [['state', 'not in', ['draft', 'cancel']], ['company_id', 'in', companies]]},
            {'key': 'position_ids', 'label': self.env._("Budgetary Positions"), 'model': 'account.budget.position',
             'icon': 'category', 'domain': [['company_id', 'in', companies]]},
            *self._odr_filters('analytic_account_ids'),
        ]

    @api.model
    def _odr_has_committed(self):
        # the confirmed purchase orders, with Budget Management for purchases
        return 'committed_amount' in self.env['account.budget.line']._fields

    @api.model
    def _om_get_columns(self, options):
        columns = [
            {'key': 'date', 'label': self.env._("Date"), 'type': 'date', 'detail_only': True},
            {'key': 'label', 'label': self.env._("Label"), 'type': 'char', 'detail_only': True},
            {'key': 'planned', 'label': self.env._("Planned"), 'type': 'monetary', 'aggregate': 'sum', 'drill': True},
            {'key': 'theoretical', 'label': self.env._("Planned to Date"), 'type': 'monetary', 'aggregate': 'sum',
             'drill': True, 'help': self.env._("What is planned up to today.")},
            {'key': 'actual', 'label': self.env._("Actual"), 'type': 'monetary', 'aggregate': 'sum', 'drill': True},
        ]
        variance_help = self.env._("Planned less actual: what is left to spend, or still to earn.")
        if self._odr_has_committed():
            columns.append({'key': 'committed', 'label': self.env._("Committed"), 'type': 'monetary',
                            'aggregate': 'sum', 'help': self.env._("Confirmed purchase orders not billed yet.")})
            variance_help = self.env._(
                "Planned less actual and committed: what is left to spend, or still to earn.")
        return columns + [
            {'key': 'variance', 'label': self.env._("Variance"), 'type': 'monetary', 'aggregate': 'sum',
             'help': variance_help},
            {'key': 'used', 'label': self.env._("Used %"), 'type': 'percent',
             'help': self.env._("Actual as a percentage of planned.")},
        ]

    @api.model
    def _om_notice(self, options):
        date_from, date_to = fields.Date.to_date(options['date_from']), fields.Date.to_date(options['date_to'])
        if any(line.date_from < date_from or line.date_to > date_to for line in self._odr_budget_lines(options)):
            return self.env._("Some budget lines run over the period of the report: they count with the amounts of "
                              "their whole period.")
        return super()._om_notice(options)

    # ------------------------------------------------------------------
    # Rows: one per budget line
    # ------------------------------------------------------------------

    @api.model
    def _odr_line_domain(self, options):
        domain = [('company_id', 'in', self._odr_company_ids()), ('budget_state', 'not in', ('draft', 'cancel'))]
        if options['position_ids']:
            domain.append(('position_id', 'in', options['position_ids']))
        if options.get('analytic_account_ids'):
            domain.append(('analytic_account_id', 'in', options['analytic_account_ids']))
        return domain

    @api.model
    def _odr_budget_lines(self, options):
        domain = [*self._odr_line_domain(options), ('date_from', '<=', options['date_to']),
                  ('date_to', '>=', options['date_from'])]
        if options['budget_ids']:
            domain.append(('budget_id', 'in', options['budget_ids']))
        return self.env['account.budget.line'].search(domain)

    @api.model
    def _odr_line_dimensions(self, line, budget, date_from, date_to):
        return {
            'type_id': line.budget_type,
            'budget_id': budget.id,
            'position_id': line.position_id.id,
            'analytic_id': line.analytic_account_id.id,
            'period_id': '%s:%s' % (date_from, date_to),
        }

    @api.model
    def _om_get_rows(self, options):
        rows = []
        committed_shown = self._odr_has_committed()
        for line in self._odr_budget_lines(options):
            company = line.company_id
            planned = self._odr_convert(line.planned_amount, company)
            actual = self._odr_convert(line.practical_amount, company)
            row = {
                **self._odr_line_dimensions(line, line.budget_id, line.date_from, line.date_to),
                'line': line.id,
                'planned': planned,
                'theoretical': self._odr_convert(line.theoretical_amount, company),
                'actual': actual,
                'variance': planned - actual,
            }
            if committed_shown:
                row['committed'] = self._odr_convert(line.committed_amount, company)
                row['variance'] -= row['committed']
            rows.append(row)
        return rows

    @api.model
    def _om_names(self, dim, ids):
        if dim == 'period':
            return {key: self._odr_line_period_name(key) for key in ids}
        return super()._om_names(dim, ids)

    @api.model
    def _odr_line_period_name(self, key):
        """The name of the period of a budget line: a month, a quarter, a year, or its dates."""
        start, end = (fields.Date.to_date(day) for day in key.split(':'))
        months = next((count for count in (1, 3, 12) if start.day == 1
                       and start + relativedelta(months=count, days=-1) == end), 0)
        if months == 1:
            return format_date(self.env, start, date_format='MMM yyyy')
        if months == 3 and start.month % 3 == 1:
            return 'Q%s %s' % (start.month // 3 + 1, start.year)
        if months == 12 and start.month == 1:
            return str(start.year)
        return '%s - %s' % (self._om_format_date(start), self._om_format_date(end))

    # ------------------------------------------------------------------
    # Revenues and expenses: the first level, whatever the grouping
    # ------------------------------------------------------------------

    @api.model
    def _om_build_tree(self, rows, options, columns):
        tree, total = super()._om_build_tree(rows, {**options, 'group_by': ['type', *options['group_by']]}, columns)
        if len(tree) > 1:
            # a revenue and an expense do not add up: what the revenues leave
            sides = {node['res_id']: node['values'] for node in tree}
            keys = [column['key'] for column in columns
                    if column['key'] in NET_KEYS or column.get('compare_of') and column['aggregate'] == 'sum']
            total.update(name=self.env._("Revenues less expenses"), values={
                key: (sides['revenue'].get(key) or 0.0) - (sides['expense'].get(key) or 0.0) for key in keys})
            self._om_compare_node(total, options)
        return tree, total

    @api.model
    def _om_finalize_node(self, node, options):
        values = node['values']
        values['used'] = values['actual'] / values['planned'] * 100 if values.get('planned') else False

    @api.model
    def _om_sort_nodes(self, nodes, options):
        result = super()._om_sort_nodes(nodes, options)
        sort = options.get('sort') or {}
        if nodes and nodes[0]['dim'] == 'period' and sort.get('key', 'name') == 'name':
            nodes.sort(key=lambda node: node['res_id'], reverse=sort.get('dir') == 'desc')
        return result

    # ------------------------------------------------------------------
    # Comparison with the previous budget
    # ------------------------------------------------------------------

    @api.model
    def _om_compare_choices(self):
        return [{'key': 'previous_budget', 'label': self.env._("Previous budget")}]

    @api.model
    def _om_all_compare_choices(self):
        return self._om_compare_choices()

    @api.model
    def _om_compare_periods(self, options):
        if not options.get('compare'):
            return []
        return [{'date_from': options['date_from'], 'date_to': options['date_to'],
                 'label': self.env._("Previous budget") if not index
                 else self.env._("%s budgets before", index + 1)}
                for index in range(options['compare_periods'])]

    @api.model
    def _odr_previous_budget(self, budget):
        """The last budget of the company that ended before ``budget`` starts and plans something it plans too; of
        several ending the same day, the one with the most in common."""
        def keys_of(lines):
            return {(line.budget_type, line.position_id.id, line.analytic_account_id.id) for line in lines}

        planned = keys_of(budget.line_ids)
        candidates = [(previous, len(keys_of(previous.line_ids) & planned))
                      for previous in self.env['account.budget'].search([
                          ('company_id', '=', budget.company_id.id), ('state', 'not in', ('draft', 'cancel')),
                          ('date_to', '<', budget.date_from)])]
        candidates = [(previous, common) for previous, common in candidates if common]
        if not candidates:
            return self.env['account.budget']
        return max(candidates, key=lambda entry: (entry[0].date_to, entry[1], entry[0].id))[0]

    @api.model
    def _om_compare_rows(self, options, rows):
        """The lines of the budgets before those shown, under the budget they are compared with; their periods
        moved to it, as the copy of a budget to a next period does."""
        result = []
        match = self._om_compare_match_keys(options)
        shown = {tuple(row.get(key) for key in match) for row in rows}
        for budget in self._odr_budget_lines(options).budget_id:
            previous = budget
            for index, _period in enumerate(self._om_compare_periods(options)):
                previous = self._odr_previous_budget(previous)
                if not previous:
                    break
                suffix = self._om_compare_suffix(index)
                if budget.date_from.day == 1 and previous.date_from.day == 1:
                    delta = relativedelta(budget.date_from, previous.date_from)
                else:
                    delta = relativedelta(days=(budget.date_from - previous.date_from).days)
                for line in self.env['account.budget.line'].search(
                        [*self._odr_line_domain(options), ('budget_id', '=', previous.id)]):
                    date_from, date_to = (budget._shift_date(day, delta) for day in (line.date_from, line.date_to))
                    if date_from > fields.Date.to_date(options['date_to']) \
                            or date_to < fields.Date.to_date(options['date_from']):
                        continue
                    row = {
                        **self._odr_line_dimensions(line, budget, date_from, date_to),
                        'planned' + suffix: self._odr_convert(line.planned_amount, line.company_id),
                        'actual' + suffix: self._odr_convert(line.practical_amount, line.company_id),
                        '_cmp': True,
                    }
                    if not options['search'] or tuple(row.get(key) for key in match) in shown:
                        result.append(row)
        return result

    # ------------------------------------------------------------------
    # Journal items
    # ------------------------------------------------------------------

    @api.model
    def _om_node_line(self, node, options):
        line = super()._om_node_line(node, options)
        if node['rows']:
            line.update(drill=True, drill_label=self.env._("Journal items"))
        else:
            # only planned by the previous budget
            line['has_children'] = bool(node['children'])
        return line

    @api.model
    def _om_lines(self, data, options, parent_id=False, offset=0, limit=PAGE_SIZE):
        node = parent_id and self._om_find_node(data['tree'], parent_id)
        if not node or node['children']:
            return super()._om_lines(data, options, parent_id, offset, limit)
        return self._odr_item_pages(node, offset, limit)

    @api.model
    def _odr_node_budget_lines(self, node):
        return self.env['account.budget.line'].browse([row['line'] for row in node['rows']])

    @api.model
    def _odr_item_pages(self, node, offset, limit):
        """The items the actual amount of a node adds up, budget line by budget line: (lines, how many more)."""
        lines, left = [], 0
        for budget_line in self._odr_node_budget_lines(node).sorted('date_from'):
            model, domain = budget_line._get_practical_items()
            count = self.env[model].search_count(domain)
            room = limit - len(lines) if limit else None
            if offset >= count or room == 0:
                left += count if room == 0 else 0
                offset = max(offset - count, 0)
                continue
            items = self.env[model].search(domain, order='date, id', offset=offset, limit=room)
            lines += [self._odr_item_line(node, budget_line, item) for item in items]
            left += count - offset - len(items)
            offset = 0
        return lines, left

    @api.model
    def _odr_item_line(self, node, budget_line, item):
        if item._name == 'account.move.line':
            move, income, label = item.move_id, -item.balance, self._odr_label(item)
        else:
            move, income, label = item.move_line_id.move_id, item.amount, item.name
        actual = -income if budget_line.budget_type == 'expense' else income
        return self._om_line(
            '%s|line-%s-%s' % (node['id'], budget_line.id, item.id), move.name or label, {
                'date': fields.Date.to_string(item.date),
                'label': label or '',
                'actual': self._odr_convert(actual, budget_line.company_id),
            }, parent_id=node['id'], level=node['level'] + 1, kind='detail',
            open_record=(move._name, move.id) if move else (item._name, item.id))

    @api.model
    def _om_line_action(self, options, line_id):
        return self._om_cell_action(options, line_id, 'actual')

    @api.model
    def _om_cell_action(self, options, line_id, column_key):
        """The items of an actual amount; the budget lines of the planned ones."""
        node = self._om_find_node(self._om_compute_cached(options)['tree'], line_id)
        if not node or not node['rows']:
            return False
        budget_lines = self._odr_node_budget_lines(node)
        domains = {}
        for budget_line in budget_lines:
            model, domain = budget_line._get_practical_items()
            domains.setdefault(model, []).append(domain)
        model, parts = next(iter(domains.items()))
        domain = list(Domain.OR(parts))
        # budget lines counting journal items and others analytic items, or the same items twice: no list of items
        # adds up to the figure
        if column_key != 'actual' or len(domains) > 1 or self.env[model].search_count(domain) != sum(
                self.env[model].search_count(part) for part in parts):
            action = self.env['ir.actions.act_window']._for_xml_id(
                'om_account_budget.action_account_budget_line_analysis')
            action.update({
                'name': node['name'], 'domain': [('id', 'in', budget_lines.ids)], 'context': {},
                'views': [(False, 'list'), (False, 'form')], 'view_mode': 'list,form', 'view_id': False,
            })
            return action
        if model == 'account.move.line':
            return self._odr_journal_items_action(domain, node['name'])
        action = self.env['ir.actions.act_window']._for_xml_id('analytic.account_analytic_line_action_entries')
        action.update({'name': node['name'], 'domain': domain, 'context': {'create': False}, 'target': 'current'})
        action.pop('path', None)
        return action
