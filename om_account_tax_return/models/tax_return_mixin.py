"""The frame of a tax return: periods, figures read from a tax report of the localization, adjustments and figures
changed by hand kept when the return is computed again, checks of the documents of the period, filing with the
reference of the tax authority, the Tax Closing that locks the period, and the Excel and PDF working papers.

The mixins hold no relational field to each other: a return model defines ``line_ids``, ``adjustment_ids`` and
``check_ids`` towards its own models (``_om_line_model``...), each of them a ``return_id`` towards it. The generic
``om.tax.return`` (tax_return.py) is built this way; a country module may build its own return on the mixins.

What a country module defines (all optional):

- ``_om_default_report(company)``: the tax report the figures come from;
- ``_om_due_date(date_to)``: the last day to file and pay;
- ``_om_check_values()``: extend it with the checks of the country (call super);
- ``_om_selection_reason()`` on the adjustment model: the reasons of an adjustment;
- ``_om_column_of(expression)``: which column of the return a figure of the report goes to;
- ``_om_close_before_filing()``: True to refuse filing before the Tax Closing (default: the Tax Closing is opened
  right after filing).
"""
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.binary import BinaryBytes

from odoo.addons.accounting_pdf_reports.report.report_tax_grid import _Evaluator

from . import return_file

# the columns of the return: the label of an expression of the tax report -> field of the return line
COLUMNS = {'base': 'base', 'net': 'base', 'balance': 'base', 'tax': 'tax', 'adj': 'adjustment',
           'adjustment': 'adjustment'}
FIGURES = ('base', 'tax', 'adjustment')
SEVERITIES = [('error', 'To Fix'), ('warning', 'To Check'), ('info', 'Information')]
REASONS = [
    ('bad_debt', 'Bad debt relief'),
    ('bad_debt_recovery', 'Bad debt recovered'),
    ('apportionment', 'Input tax apportionment'),
    ('capital_asset', 'Capital asset adjustment'),
    ('correction', 'Correction of an earlier period'),
    ('other', 'Other'),
]


class OmTaxReturnMixin(models.AbstractModel):
    _name = 'om.tax.return.mixin'
    _description = 'Tax Return (frame)'
    _inherit = ['mail.thread']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    _om_line_model = None
    _om_adjustment_model = None
    _om_check_model = None
    # the context key that lets the computation write on the return and its lines
    _om_compute_key = 'om_tax_return_compute'

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True,
        help="Company filing the return. The entries of its branches are included.")
    currency_id = fields.Many2one(related='company_id.currency_id')
    vat = fields.Char(string='Tax ID', related='company_id.vat')
    period_type = fields.Selection(
        [('monthly', 'Monthly'), ('quarterly', 'Quarterly'), ('yearly', 'Yearly')], string='Tax Period',
        required=True, default=lambda self: self.env.company.om_tax_return_period or 'quarterly')
    date_from = fields.Date(
        string='Period', required=True, default=lambda self: self._default_date_from(),
        help="First day of the tax period. Quarterly and yearly periods start in the months of the Accounting "
             "settings.")
    date_to = fields.Date(string='To', compute='_compute_dates', store=True)
    date_due = fields.Date(string='Due Date', compute='_compute_dates', store=True,
                           help="Last day to file the return and pay the tax.")
    state = fields.Selection(
        [('draft', 'Draft'), ('filed', 'Filed')], string='Status', default='draft', required=True, tracking=True)
    reference = fields.Char(
        string='Filing Reference', tracking=True, copy=False,
        help="Reference given by the tax authority when the return is submitted.")
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    filed_on = fields.Datetime(string='Marked as Filed On', readonly=True, copy=False)
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    period_closed = fields.Boolean(
        string='Taxes Closed', compute='_compute_period_closed',
        help="The tax lock date of the company covers the period, as set by the Tax Closing.")
    xlsx_file = fields.Binary(string='Excel File', readonly=True, attachment=True, copy=False)
    xlsx_filename = fields.Char(readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Periods
    # ------------------------------------------------------------------

    @api.model
    def _om_period_months(self, period_type):
        return {'monthly': 1, 'quarterly': 3, 'yearly': 12}.get(period_type, 1)

    @api.model
    def _om_first_month(self, company):
        return int(company.om_tax_return_first_month or 1)

    @api.model
    def _om_period_start(self, company, day, period_type):
        """First day of the tax period of ``company`` that contains ``day``."""
        start = day.replace(day=1)
        months = self._om_period_months(period_type)
        if months > 1:
            start -= relativedelta(months=(start.month - self._om_first_month(company)) % months)
        return start

    @api.model
    def _default_date_from(self):
        company = self.env.company
        period_type = company.om_tax_return_period or 'quarterly'
        current = self._om_period_start(company, fields.Date.context_today(self), period_type)
        return self._om_period_start(company, current - relativedelta(days=1), period_type)

    @api.model
    def _om_due_date(self, date_to):
        """The last day to file and pay: the last day of the month after the period, unless the country says
        otherwise."""
        return date_to + relativedelta(days=1) + relativedelta(months=1, days=-1)

    @api.depends('date_from', 'period_type')
    def _compute_dates(self):
        for record in self:
            if not record.date_from:
                record.date_to = record.date_due = False
                continue
            months = record._om_period_months(record.period_type)
            record.date_to = record.date_from.replace(day=1) + relativedelta(months=months, days=-1)
            record.date_due = record._om_due_date(record.date_to)

    @api.model
    def _om_return_label(self):
        return self.env._("Tax Return")

    @api.depends('date_from', 'date_to', 'period_type')
    def _compute_name(self):
        for record in self:
            label = record._om_return_label()
            if not record.date_from or not record.date_to:
                record.name = label
            elif record.period_type == 'monthly':
                record.name = self.env._("%(label)s %(period)s", label=label,
                                         period=record.date_from.strftime('%b %Y'))
            else:
                record.name = self.env._("%(label)s %(start)s - %(end)s", label=label,
                                         start=record.date_from.strftime('%b %Y'),
                                         end=record.date_to.strftime('%b %Y'))

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.date_from.day != 1:
                raise ValidationError(self.env._("A tax period starts on the first day of a month."))
            if record._om_period_start(record.company_id, record.date_from, record.period_type) != record.date_from:
                raise ValidationError(self.env._(
                    "The tax periods of %(company)s start in the month set in the Accounting settings (First Month "
                    "of a Tax Period).", company=record.company_id.name))

    @api.constrains('company_id', 'date_from', 'date_to')
    def _check_overlap(self):
        for record in self:
            if self.search_count([('id', '!=', record.id), ('company_id', '=', record.company_id.id),
                                  ('date_from', '<=', record.date_to), ('date_to', '>=', record.date_from)]
                                 + record._om_overlap_domain(), limit=1):
                raise ValidationError(self.env._("The period overlaps another return of the company."))

    def _om_overlap_domain(self):
        """The other returns that cannot share a day of the period with this one."""
        return []

    @api.depends('company_id', 'date_to')
    def _compute_period_closed(self):
        for record in self:
            record.period_closed = record._om_period_closed()

    def _om_period_closed(self):
        self.ensure_one()
        if not self.date_to or not self.company_id:
            return False
        lock_date = self.company_id.with_context(ignore_exceptions=True).user_tax_lock_date
        return bool(lock_date and lock_date >= self.date_to)

    def _om_compute_check_counts(self):
        """``error_count`` and ``warning_count``: the checks to fix and to check, not reviewed (the return model
        declares the fields and their dependencies on its checks)."""
        for record in self:
            record.error_count = len(record.check_ids.filtered(
                lambda check: check.severity == 'error' and not check.reviewed))
            record.warning_count = len(record.check_ids.filtered(
                lambda check: check.severity == 'warning' and not check.reviewed))

    # ------------------------------------------------------------------
    # Figures: a tax report of the localization
    # ------------------------------------------------------------------

    def _om_report(self):
        """The tax report the figures come from."""
        self.ensure_one()
        return self._om_default_report(self.company_id)

    @api.model
    def _om_default_report(self, company):
        """The tax report of the fiscal country of ``company``: a variant of the generic tax report with lines."""
        generic = self.env.ref('account.generic_tax_report', raise_if_not_found=False)
        if not generic:
            return self.env['account.report']
        return self.env['account.report'].search([
            ('root_report_id', '=', generic.id), ('line_ids', '!=', False),
            ('country_id', '=', company.account_fiscal_country_id.id),
        ], order='sequence, id', limit=1)

    def _om_evaluator(self, overrides=None):
        """The evaluator of the tax report on the period; ``overrides`` ({expression id: value}) replace the
        figures of the books, so that the totals of the report follow them."""
        self.ensure_one()
        evaluator = _Evaluator(self.env, self._om_report(), {
            'date_from': self.date_from,
            'date_to': self.date_to,
            'target_move': 'posted',
            'used_context': {'company_id': self.company_id.id},
        })
        evaluator.cache.update(overrides or {})
        return evaluator

    @api.model
    def _om_column_of(self, expression):
        """The column of the return of an expression of the report, or None when it is not a figure of it."""
        return COLUMNS.get(expression.label)

    @api.model
    def _om_box(self, report_line):
        """The box of a line of the report: its code without the prefix of the country, else the number its
        name starts with."""
        code = report_line.code or ''
        if '_' in code:
            return code.split('_', 1)[1]
        name = (report_line.name or '').strip()
        number = name.split(' ', 1)[0].rstrip('.') if name else ''
        return number if number[:1].isdigit() else code

    def _om_report_lines(self):
        """The lines of the report in their order (the children after their parent)."""
        lines = self.env['account.report.line']

        def walk(report_lines):
            nonlocal lines
            for report_line in report_lines.sorted(lambda line: (line.sequence, line.id)):
                lines |= report_line
                walk(report_line.children_ids)

        walk(self._om_report().line_ids.filtered(lambda line: not line.parent_id))
        return lines

    def _om_line_expressions(self, report_line):
        """{column: expression} of a line of the report."""
        expressions = {}
        for expression in report_line.expression_ids:
            column = self._om_column_of(expression)
            if column and column not in expressions:
                expressions[column] = expression
        return expressions

    @api.model
    def _om_is_input(self, expressions):
        """Whether the figures of a line come from the books (not a total of other lines)."""
        return bool(expressions) and all(expression.engine != 'aggregation' for expression in expressions.values())

    def _om_books(self):
        """{report line: {column: value}} of the figures of the books for the period."""
        self.ensure_one()
        evaluator = self._om_evaluator()
        currency = self.currency_id
        books = {}
        for report_line in self._om_report_lines():
            books[report_line] = {column: currency.round(evaluator.value(expression) or 0.0)
                                  for column, expression in self._om_line_expressions(report_line).items()}
        return books

    def action_compute(self):
        """Read the figures of the books into the boxes. The adjustments and the figures changed by hand stay."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            if not record._om_report():
                raise UserError(self.env._(
                    "No tax report was found for %(company)s: install the localization of its fiscal country.",
                    company=record.company_id.name))
            Line = self.env[record._om_line_model].with_context(**{record._om_compute_key: True})
            existing = {line.report_line_id: line for line in record.line_ids}
            vals_list = []
            for sequence, (report_line, values) in enumerate(record._om_books().items(), start=1):
                expressions = record._om_line_expressions(report_line)
                vals = {'sequence': sequence, 'name': report_line.name, 'box': record._om_box(report_line),
                        'level': report_line.hierarchy_level,
                        'display_type': False if expressions else 'line_section',
                        'is_input': record._om_is_input(expressions),
                        **{'has_%s' % column: column in values for column in FIGURES},
                        **{'books_%s' % column: values.get(column, 0.0) for column in FIGURES}}
                if report_line in existing:
                    existing.pop(report_line).with_context(**{record._om_compute_key: True}).write(vals)
                else:
                    vals_list.append({'return_id': record.id, 'report_line_id': report_line.id, **vals})
            Line.create(vals_list)
            # boxes of lines no longer in the report
            for line in existing.values():
                line.with_context(**{record._om_compute_key: True}).unlink()
            record.with_context(**{record._om_compute_key: True}).write({
                'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False})
            record._om_refresh()
            record._om_run_checks()
        return True

    def _om_refresh(self):
        """The figures of the boxes: the books plus the adjustments entered on the return, the figures changed
        by hand kept; the totals of the report follow them."""
        for record in self:
            if not record.line_ids or not record._om_report():
                continue
            currency = record.currency_id
            context = {record._om_compute_key: True}
            adjusted = defaultdict(lambda: defaultdict(float))
            for adjustment in record.adjustment_ids:
                for column in FIGURES:
                    adjusted[adjustment.line_id.id][column] += adjustment[column]
            overrides = {}
            for line in record.line_ids.filtered('is_input'):
                vals = {}
                for column in FIGURES:
                    computed = currency.round(line['books_%s' % column] + adjusted[line.id][column])
                    vals['computed_%s' % column] = computed
                    if not line.is_manual:
                        vals[column] = computed
                line.with_context(**context).write(vals)
                for column, expression in record._om_line_expressions(line.report_line_id).items():
                    overrides[expression.id] = line[column]
            evaluator = record._om_evaluator(overrides)
            for line in record.line_ids.filtered(lambda line: not line.is_input and not line.display_type):
                vals = {}
                for column, expression in record._om_line_expressions(line.report_line_id).items():
                    value = currency.round(evaluator.value(expression) or 0.0)
                    vals.update({column: value, 'computed_%s' % column: value})
                line.with_context(**context).write(vals)

    def _om_differences(self):
        """The boxes whose figures of the books changed since the return was computed."""
        self.ensure_one()
        stored = {line.report_line_id: line for line in self.line_ids}
        currency = self.currency_id
        boxes = []
        for report_line, values in self._om_books().items():
            line = stored.get(report_line)
            if not line:
                boxes.append(self._om_box(report_line) or report_line.name)
            elif any(not currency.is_zero(line['books_%s' % column] - value) for column, value in values.items()):
                boxes.append(line.box or line.name)
        return boxes

    def _om_result_line(self):
        """The box of the tax payable (negative: recoverable): the last line of the report with a tax figure, else
        the last line with a figure."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: not line.display_type).sorted('sequence')
        return (lines.filtered('has_tax') or lines)[-1:]

    # ------------------------------------------------------------------
    # The journal items of a box
    # ------------------------------------------------------------------

    def _om_box_items(self, report_line, evaluator=None):
        """[(journal item, column, value)] of a box: the items carrying the tax grids of its tax_tags expressions,
        each with the value it gives to the box."""
        self.ensure_one()
        Tag = self.env['account.account.tag']
        country = self._om_report().country_id or self.company_id.account_fiscal_country_id
        evaluator = evaluator or self._om_evaluator()
        found = []
        for expression, column, sign in self._om_tag_expressions(report_line):
            tags = Tag._get_tax_tags(expression.formula, country.id)
            if not tags:
                continue
            sign *= -1 if expression.formula.startswith('-') else 1
            items = self.env['account.move.line'].search(
                evaluator._domain(expression.date_scope) & Domain('tax_tag_ids', 'in', tags.ids),
                order='date, move_id, id')
            found += [(item, column, sign * item.balance) for item in items]
        return found

    def _om_tag_expressions(self, report_line):
        """[(tax_tags expression, column, sign)] of a line: the expressions of the columns, and the tax_tags
        expressions they add up through the aggregation formulas of the same line."""
        by_label = {expression.label: expression for expression in report_line.expression_ids}
        code = report_line.code
        found = {}

        def walk(expression, column, sign, seen):
            if expression.engine == 'tax_tags':
                found.setdefault(expression, (column, sign))
            elif expression.engine == 'aggregation' and code and expression.label not in seen:
                seen = seen | {expression.label}
                for minus, label in self._om_formula_terms(expression.formula, code):
                    if label in by_label:
                        walk(by_label[label], column, -sign if minus else sign, seen)

        expressions = self._om_line_expressions(report_line)
        for column, expression in expressions.items():
            if expression.engine == 'tax_tags':
                found[expression] = (column, 1)
        for column, expression in expressions.items():
            walk(expression, column, 1, frozenset())
        # a box worked out from another box (tax = base x rate) still lists the items of its own grids
        if len(expressions) == 1:
            column = next(iter(expressions))
            for expression in report_line.expression_ids.filtered(lambda e: e.engine == 'tax_tags'):
                found.setdefault(expression, (column, 1))
        return [(expression, column, sign) for expression, (column, sign) in found.items()]

    @api.model
    def _om_formula_terms(self, formula, code):
        """[(minus, label)] of the terms ``<code>.<label>`` of an aggregation formula."""
        text = formula or ''
        for char in '+-*/(),':
            text = text.replace(char, ' %s ' % char)
        terms, previous = [], ''
        for token in text.split():
            if token.startswith(code + '.'):
                terms.append((previous == '-', token[len(code) + 1:]))
            previous = token
        return terms

    # ------------------------------------------------------------------
    # Working papers: Excel and PDF
    # ------------------------------------------------------------------

    def _om_export_data(self):
        """The return as plain data for the Excel and PDF working papers: the boxes, the journal items of each box
        (the listing of the sales and purchases of the period), the adjustments and the checks."""
        self.ensure_one()
        _ = self.env._
        evaluator = self._om_evaluator()
        boxes, details = [], []
        for line in self.line_ids.sorted('sequence'):
            boxes.append({
                'box': line.box or '', 'name': line.name, 'level': line.level,
                'section': line.display_type == 'line_section', 'manual': line.is_manual, 'note': line.note or '',
                **{column: line[column] if line['has_%s' % column] else None for column in FIGURES},
            })
            if not line.can_drill:
                continue
            for item, column, value in self._om_box_items(line.report_line_id, evaluator):
                partner = item.move_id.commercial_partner_id
                details.append({
                    'box': line.box or line.name, 'column': column, 'date': item.date, 'move': item.move_id.name,
                    'ref': item.move_id.ref or '', 'partner': partner.name or '', 'vat': partner.vat or '',
                    'label': item.name or '', 'account': item.account_id.code or '', 'value': value,
                })
        reasons = dict(self.env[self._om_adjustment_model]._fields['reason']._description_selection(self.env))
        severities = dict(self.env[self._om_check_model]._fields['severity']._description_selection(self.env))
        columns = dict(base=_("Amount"), tax=_("Tax Amount"), adjustment=_("Adjustment"))
        return {
            'title': self.name,
            'company': self.company_id.name,
            'vat': self.company_id.vat or '',
            'date_from': self.date_from,
            'date_to': self.date_to,
            'date_due': self.date_due,
            'state': dict(self._fields['state']._description_selection(self.env))[self.state],
            'reference': self.reference or '',
            'currency': self.currency_id.name,
            'columns': [column for column in FIGURES if any(self.line_ids.mapped('has_%s' % column))],
            'boxes': boxes,
            'details': details,
            'adjustments': [{
                'box': adjustment.line_id.box or adjustment.line_id.name, 'reason': reasons.get(adjustment.reason, ''),
                'base': adjustment.base, 'tax': adjustment.tax, 'adjustment': adjustment.adjustment,
                'note': adjustment.note or '',
            } for adjustment in self.adjustment_ids],
            'checks': [{'severity': severities.get(check.severity, ''), 'message': check.message,
                        'reviewed': check.reviewed} for check in self.check_ids],
            'labels': {
                **columns, 'columns': columns,
                'box': _("Box"), 'description': _("Description"), 'date': _("Date"), 'move': _("Entry"),
                'ref': _("Reference"), 'partner': _("Partner"), 'vat': _("Tax ID"), 'label': _("Label"),
                'account': _("Account"), 'value': _("Value"), 'column': _("Column"), 'reason': _("Reason"),
                'note': _("Note"), 'severity': _("Level"), 'check': _("Check"), 'reviewed': _("Reviewed"),
                'company': _("Company"), 'period': _("Period"), 'due': _("Due Date"), 'status': _("Status"),
                'reference': _("Filing Reference"), 'edited': _("Edited"), 'yes': _("Yes"),
                'sheet_return': _("Return"), 'sheet_details': _("Transactions"),
                'sheet_adjustments': _("Adjustments"), 'sheet_checks': _("Checks"),
            },
        }

    def _om_xlsx_filename(self):
        self.ensure_one()
        vat = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        return 'Tax_Return_%s_%s.xlsx' % (vat, self.date_to.strftime('%Y%m'))

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        filename = self._om_xlsx_filename()
        self.with_context(**{self._om_compute_key: True}).write({
            'xlsx_file': BinaryBytes(return_file.build_xlsx(self._om_export_data()), filename),
            'xlsx_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_period_domain(self):
        self.ensure_one()
        return [('company_id', 'child_of', self.company_id.id), ('date', '>=', self.date_from),
                ('date', '<=', self.date_to)]

    def _om_report_tags(self):
        """All the tax grids of the report."""
        report = self._om_report()
        country = report.country_id or self.company_id.account_fiscal_country_id
        Tag = self.env['account.account.tag']
        return Tag.union([Tag._get_tax_tags(expression.formula, country.id) for expression in
                           report.line_ids.expression_ids.filtered(lambda e: e.engine == 'tax_tags')])

    def _om_check_values(self):
        """[{'severity', 'code', 'message', 'move_id', 'partner_id'}] of the return, the documents and the settings
        of the period. A country module adds its own checks (call super)."""
        self.ensure_one()
        company = self.company_id
        checks = []
        _ = self.env._

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        if not self.compute_date:
            add('error', 'compute', _("Compute the return first."))
        if not company.vat:
            add('error', 'company_vat', _("The tax ID of %(company)s is missing.", company=company.name),
                partner=company.partner_id)
        Move = self.env['account.move']
        MoveLine = self.env['account.move.line']
        period = self._om_period_domain()
        documents = ('out_invoice', 'out_refund', 'in_invoice', 'in_refund', 'out_receipt', 'in_receipt')
        for move in Move.search(period + [('state', '=', 'draft'), ('move_type', 'in', documents)]):
            add('warning', 'draft', _("%(move)s is a draft dated in the period: it is not in the return.",
                                      move=move.display_name), move)
        tags = self._om_report_tags()
        if tags:
            refunds = MoveLine.search(period + [
                ('parent_state', '=', 'posted'), ('tax_tag_ids', 'in', tags.ids),
                ('move_id.move_type', 'in', ('out_refund', 'in_refund')), ('move_id.reversed_entry_id', '=', False),
            ]).move_id
            for move in refunds:
                add('warning', 'refund_origin', _("%(move)s: credit note without the invoice it corrects.",
                                                  move=move.name), move)
        # taxes that reach no box of the return
        lines = MoveLine.search(period + [
            ('parent_state', '=', 'posted'), ('display_type', '=', 'product'), ('tax_ids', '!=', False),
            ('journal_id.type', 'in', ('sale', 'purchase')),
        ])
        # the grids of a cash basis tax are on the entries of the payments, not on the invoice
        caba_tags = {tax: tax.repartition_line_ids.tag_ids for tax in lines.tax_ids
                     if tax.tax_exigibility == 'on_payment'}

        def reaches_box(line):
            return bool(line.tax_tag_ids & tags) or any(
                caba_tags[tax] & tags for tax in line.tax_ids if tax in caba_tags)

        for move, move_lines in lines.grouped('move_id').items():
            missing = move_lines.filtered(lambda line: not reaches_box(line))
            if missing:
                add('info', 'no_box', _("%(move)s: %(taxes)s reach no box of the return.", move=move.name,
                                        taxes=', '.join(missing.tax_ids.mapped('name'))), move)
        # documents posted in a filed period after it was filed
        filed = self.search([('company_id', '=', company.id), ('state', '=', 'filed'), ('id', '!=', self.id or 0),
                             ('filed_on', '!=', False)])
        for other in filed:
            late = MoveLine.search([
                ('company_id', 'child_of', company.id), ('parent_state', '=', 'posted'),
                ('date', '>=', other.date_from), ('date', '<=', other.date_to),
                ('move_id.create_date', '>', other.filed_on), ('tax_tag_ids', 'in', tags.ids),
            ]).move_id
            for move in late:
                add('error', 'after_filing', _("%(move)s was entered after %(name)s was filed: it is not in that "
                                               "return.", move=move.name, name=other.name), move)
        if not self._om_period_closed():
            add('info', 'tax_closing', _("The taxes of the period are not closed yet (Tax Closing)."))
        return checks

    def _om_run_checks(self):
        """Run the checks again; a check marked as reviewed stays reviewed."""
        for record in self:
            Check = self.env[record._om_check_model]
            reviewed = {(check.code, check.move_id.id, check.partner_id.id) for check in record.check_ids
                        if check.reviewed}
            record.check_ids.unlink()
            Check.create([{
                **values, 'return_id': record.id, 'sequence': index,
                'reviewed': (values['code'], values['move_id'], values['partner_id']) in reviewed,
            } for index, values in enumerate(record._om_check_values(), start=1)])

    def action_run_checks(self):
        if any(record.state != 'draft' for record in self):
            raise UserError(self.env._("The checks run on draft returns."))
        self._om_run_checks()
        return True

    # ------------------------------------------------------------------
    # Filing
    # ------------------------------------------------------------------

    @api.model
    def _om_close_before_filing(self):
        """Whether the taxes of the period must be closed before the return is filed."""
        return False

    def action_close_taxes(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Tax Closing"),
            'res_model': 'account.tax.closing.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_company_id': self.company_id.id,
                'default_date_from': self.date_from,
                'default_date_to': self.date_to,
            },
        }

    def action_file(self):
        """Mark the return as filed: computed, with the reference and the date of the filing, no check to fix
        left, the books unchanged since. The Tax Closing then locks the period."""
        to_close = self.browse()
        for record in self:
            if record.state != 'draft':
                continue
            if not record.compute_date:
                raise UserError(self.env._("Compute the return before marking it as filed."))
            if not record.reference or not record.filing_date:
                raise UserError(self.env._("Give the filing reference and the filing date of the return first."))
            record._om_run_checks()
            errors = record.check_ids.filtered(lambda check: check.severity == 'error' and not check.reviewed)
            if errors:
                raise UserError(self.env._("The return cannot be filed:\n%(errors)s",
                                           errors='\n'.join(errors.mapped('message'))))
            boxes = record._om_differences()
            if boxes:
                raise UserError(self.env._(
                    "The books changed since the return was computed (boxes %(boxes)s): compute it again before "
                    "filing.", boxes=', '.join(boxes)))
            if record._om_close_before_filing() and not record._om_period_closed():
                raise UserError(self.env._(
                    "Close the taxes of the period first (Close Taxes): the tax lock date keeps the figures of a "
                    "filed return from changing."))
            record.with_context(**{record._om_compute_key: True}).write(
                {'state': 'filed', 'filed_on': fields.Datetime.now()})
            if not record._om_period_closed():
                to_close |= record
        if (len(to_close) == 1 and len(self) == 1
                and self.env.user.has_group('account.group_account_manager')):
            # the taxes of the period are locked by the Tax Closing, which sets the tax lock date
            return to_close.action_close_taxes()
        return True

    def action_draft(self):
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._("Only an accounting administrator can reset a filed return."))
        self.with_context(**{self._om_compute_key: True}).write({'state': 'draft', 'filed_on': False})
        return True

    @api.model
    def _om_free_fields(self):
        """The fields a filed return still lets change."""
        return {'state', 'reference', 'filing_date', 'filed_on', 'message_main_attachment_id', 'check_ids',
                'xlsx_file', 'xlsx_filename'}

    def write(self, vals):
        if not self.env.context.get(self._om_compute_key) and vals.get('state') != 'draft' \
                and set(vals) - self._om_free_fields() and any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be deleted: reset it to draft first."))
        return super().unlink()


class OmTaxReturnLineMixin(models.AbstractModel):
    _name = 'om.tax.return.line.mixin'
    _description = 'Tax Return Box (frame)'
    _order = 'return_id, sequence, id'
    _check_company_auto = True

    # the return model sets it to the currency of the return
    currency_id = fields.Many2one('res.currency', string='Currency')
    sequence = fields.Integer(default=100)
    report_line_id = fields.Many2one('account.report.line', string='Report Line', ondelete='set null')
    box = fields.Char(string='Box')
    name = fields.Char(string='Description', required=True)
    level = fields.Integer()
    display_type = fields.Selection([('line_section', 'Section')])
    is_input = fields.Boolean(
        string='From the Books', readonly=True,
        help="The figures come from the journal items (not a total of other boxes): they can be adjusted and "
             "changed by hand.")
    has_base = fields.Boolean()
    has_tax = fields.Boolean()
    has_adjustment = fields.Boolean()
    base = fields.Monetary(string='Amount')
    tax = fields.Monetary(string='Tax Amount')
    adjustment = fields.Monetary(string='Adjustment')
    computed_base = fields.Monetary(string='Amount (Computed)', readonly=True)
    computed_tax = fields.Monetary(string='Tax Amount (Computed)', readonly=True)
    computed_adjustment = fields.Monetary(string='Adjustment (Computed)', readonly=True)
    books_base = fields.Monetary(string='Amount (Books)', readonly=True)
    books_tax = fields.Monetary(string='Tax Amount (Books)', readonly=True)
    books_adjustment = fields.Monetary(string='Adjustment (Books)', readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed by hand: the figures are kept when the return is computed again.")
    note = fields.Char(string='Note', help="Why the figures differ from the computed ones.")
    difference = fields.Monetary(string='Difference', compute='_compute_difference',
                                 help="Figures of the box minus the computed figures.")
    can_drill = fields.Boolean(compute='_compute_can_drill')

    @api.depends('base', 'tax', 'adjustment', 'computed_base', 'computed_tax', 'computed_adjustment')
    def _compute_difference(self):
        for line in self:
            line.difference = sum(line[column] - line['computed_%s' % column] for column in FIGURES)

    @api.depends('report_line_id')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = any(expression.engine == 'tax_tags' for expression in line.report_line_id.expression_ids)

    def _om_computing(self):
        return bool(self.env.context.get(self.return_id._om_compute_key or 'om_tax_return_compute'))

    def _om_check_editable(self):
        if not self._om_computing() and any(line.return_id.state == 'filed' for line in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not lines._om_computing():
            raise UserError(self.env._("The boxes come from the computation of the return."))
        return lines

    def write(self, vals):
        self._om_check_editable()
        figures = set(FIGURES).intersection(vals)
        if figures and not self._om_computing():
            if any(not line.is_input for line in self):
                raise UserError(self.env._("Totals follow the boxes: change the boxes instead."))
            result = super().write({**vals, 'is_manual': True})
            self.return_id._om_refresh()
            return result
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_reset_to_computed(self):
        for line in self:
            line._om_check_editable()
            line.with_context(**{line.return_id._om_compute_key: True}).write({'is_manual': False})
        self.return_id._om_refresh()
        return True

    def action_open_items(self):
        self.ensure_one()
        items = self.env['account.move.line'].union(
            [item for item, _column, _value in self.return_id._om_box_items(self.report_line_id)])
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Box %(box)s", box=self.box) if self.box else self.name,
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }


class OmTaxReturnAdjustmentMixin(models.AbstractModel):
    _name = 'om.tax.return.adjustment.mixin'
    _description = 'Tax Return Adjustment (frame)'
    _order = 'return_id, line_id, id'
    _check_company_auto = True

    # the return model sets it to the currency of the return
    currency_id = fields.Many2one('res.currency', string='Currency')
    reason = fields.Selection(selection='_om_selection_reason', required=True, default='other')
    base = fields.Monetary(string='Amount', help="Added to the amount of the box; negative to reduce it.")
    tax = fields.Monetary(string='Tax Amount', help="Added to the tax of the box; negative to reduce it.")
    adjustment = fields.Monetary(string='Adjustment', help="Added to the adjustment column of the box, when it has "
                                                           "one.")
    note = fields.Char()

    @api.model
    def _om_selection_reason(self):
        return REASONS

    def _om_check_line(self):
        """An adjustment goes to an input box of its own return (the adjustment model calls it from its
        constraint on ``line_id``)."""
        for record in self:
            if record.line_id.return_id != record.return_id or not record.line_id.is_input:
                raise ValidationError(self.env._(
                    "An adjustment goes to a box of the return whose figures come from the books."))

    def _om_check_editable(self):
        if any(record.return_id.state == 'filed' for record in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._om_check_editable()
        records.return_id._om_refresh()
        return records

    def write(self, vals):
        self._om_check_editable()
        returns = self.return_id
        result = super().write(vals)
        (returns | self.return_id)._om_refresh()
        return result

    def unlink(self):
        self._om_check_editable()
        returns = self.return_id
        result = super().unlink()
        returns._om_refresh()
        return result


class OmTaxReturnCheckMixin(models.AbstractModel):
    _name = 'om.tax.return.check.mixin'
    _description = 'Tax Return Check (frame)'
    _order = 'return_id, severity_order, sequence, id'
    _check_company_auto = True

    sequence = fields.Integer(default=100)
    severity = fields.Selection(SEVERITIES, string='Level', required=True, default='warning')
    severity_order = fields.Integer(compute='_compute_severity_order', store=True)
    code = fields.Char(string='Check')
    message = fields.Char(required=True)
    move_id = fields.Many2one('account.move', string='Document', ondelete='cascade', index='btree_not_null')
    partner_id = fields.Many2one('res.partner', string='Partner', ondelete='set null')
    reviewed = fields.Boolean(help="Checked and accepted: it no longer blocks the filing.")

    @api.depends('severity')
    def _compute_severity_order(self):
        order = {'error': 1, 'warning': 2, 'info': 3}
        for check in self:
            check.severity_order = order.get(check.severity, 9)

    def action_open(self):
        self.ensure_one()
        record = self.move_id or self.partner_id
        if not record:
            return self.return_id.get_formview_action()
        return {'type': 'ir.actions.act_window', 'res_model': record._name, 'res_id': record.id, 'view_mode': 'form'}

    def action_mark_reviewed(self):
        self.write({'reviewed': True})
        return True
