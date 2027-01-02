"""The Hungarian VAT return (form 65) on the tax return frame of om_account_tax_return: the lines of the form in
thousand HUF, read from the journal items of the taxes of the period, with the settlement of lines 82 to 86, the
self-revision and the summary reports of the purchase invoices (2665M)."""
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import form65, vat_xlsx
from .form65 import thousands
from .hu_calendar import next_working_day

TAX_REPORT = 'l10n_hu.tax_report'
# column of the form -> field of the line
COLUMNS = {'a': 'adjustment', 'b': 'base', 'c': 'tax'}
FIGURES = tuple(COLUMNS.values())
# section 186 (1) of the VAT Act: the least amount reclaimed, by frequency of the return
REFUND_LIMITS = {'monthly': 1000000.0, 'quarterly': 250000.0, 'yearly': 50000.0}
REFUND_GROUNDS = {'monthly': 'A', 'quarterly': 'B', 'yearly': 'C'}
# annex 2, I/B/3 of the Act on the Rules of Taxation: a return becomes monthly from 1 million HUF of tax in the year,
# a yearly one becomes quarterly from 250,000 HUF of tax (to pay or to reclaim) or above 50 million HUF of turnover
MONTHLY_LIMIT = 1000000.0
QUARTERLY_LIMIT = 250000.0
TURNOVER_LIMIT = 50000000.0
# a lower deduction increases the tax payable (section 153/C): line 31 instead of a negative figure on these lines
DECREASE_LINES = ('64', '65', '66', '68', '72', '73')


class OmL10nHuVat(models.Model):
    """A Hungarian VAT return for a month, a quarter or a year. Nothing is sent from Odoo: the figures are entered on
    the platform of NAV, then the return is marked as filed and the Tax Closing locks the period."""
    _name = 'om.l10n.hu.vat'
    _inherit = ['om.tax.return.mixin']
    _description = 'Hungarian VAT Return (65)'

    _om_line_model = 'om.l10n.hu.vat.line'
    _om_adjustment_model = 'om.l10n.hu.vat.adjustment'
    _om_check_model = 'om.l10n.hu.vat.check'

    vat = fields.Char(string='Tax Number')
    reference = fields.Char(string='NAV Receipt Number', help="The number NAV gives to the return received.")
    date_due = fields.Date(help="The 20th of the month after the month or the quarter, 25 February after the year, "
                                "moved to the next working day after a weekend or a public holiday.")
    nature = fields.Selection(
        [('O', 'O - Self-revision'), ('H', 'H - Correction without effect on the tax')], string='Nature of the Return',
        tracking=True, help="Empty for the first return of a period.")
    origin_id = fields.Many2one(
        'om.l10n.hu.vat', string='Return Corrected', ondelete='restrict', index='btree_not_null',
        domain="[('company_id', '=', company_id), ('date_from', '=', date_from), ('date_to', '=', date_to), "
               "('id', '!=', id)]",
        help="The last return of the same period: its lines 82 to 86 are the original figures of the self-revision.")
    claim_expired = fields.Boolean(
        string='Expired Claim (82 a)', help="The amount brought forward is lower than line 86 of the previous return "
                                            "because a part of the claim expired.")
    refund_requested = fields.Boolean(
        string='Reclaim the Tax', tracking=True,
        help="A negative difference goes to line 85 (tax to reclaim) when the limit is reached, else it is carried "
             "forward on line 86.")
    refund_ground = fields.Selection(
        [('A', 'A - Monthly return, from 1,000,000 HUF'), ('B', 'B - Quarterly return, from 250,000 HUF'),
         ('C', 'C - Yearly return, from 50,000 HUF'), ('D',
                                                       'D - Last return of a company that ends without successor')],
        string='Ground of the Refund', compute='_compute_refund_ground', store=True, readonly=False)
    refund_payment = fields.Selection(
        [('full', 'Pay out the whole amount'), ('keep', 'Keep it on the tax account'),
         ('transfer', 'Transfer request attached (sheet 170)')], string='Payment of the Refund', default='full')
    line_ids = fields.One2many('om.l10n.hu.vat.line', 'return_id', string='Lines')
    payable_line_ids = fields.One2many('om.l10n.hu.vat.line', 'return_id', string='Tax Payable',
                                       domain=[('section', '=', 'payable')])
    detail_line_ids = fields.One2many('om.l10n.hu.vat.line', 'return_id', string='Details of the Tax Payable',
                                      domain=[('section', '=', 'detail')])
    deductible_line_ids = fields.One2many('om.l10n.hu.vat.line', 'return_id', string='Deductible Tax',
                                          domain=[('section', '=', 'deductible')])
    settlement_line_ids = fields.One2many('om.l10n.hu.vat.line', 'return_id', string='Settlement',
                                          domain=[('section', '=', 'settlement')])
    information_line_ids = fields.One2many('om.l10n.hu.vat.line', 'return_id', string='Other Details',
                                           domain=[('section', 'in', ('information', 'summary'))])
    adjustment_ids = fields.One2many('om.l10n.hu.vat.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.hu.vat.check', 'return_id', string='Checks')
    invoice_ids = fields.One2many('om.l10n.hu.vat.invoice', 'return_id', string='Purchase Invoices (2665M)')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    amount_payable = fields.Monetary(string='Tax to Pay (84)', compute='_compute_totals', store=True)
    amount_refund = fields.Monetary(string='Tax to Reclaim (85)', compute='_compute_totals', store=True)
    amount_carried = fields.Monetary(string='Carried Forward (86)', compute='_compute_totals', store=True)
    revision_increase = fields.Monetary(
        string='Increase of the Liability', compute='_compute_revision',
        help="Line 3 of sheet 04 of a self-revision. The self-revision surcharge is not worked out.")
    revision_decrease = fields.Monetary(string='Decrease of the Liability', compute='_compute_revision',
                                        help="Line 4 of sheet 04 of a self-revision.")

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('period_type')
    def _compute_refund_ground(self):
        for record in self:
            if record.refund_ground != 'D':
                record.refund_ground = REFUND_GROUNDS.get(record.period_type)

    @api.depends('line_ids.tax', 'line_ids.box')
    def _compute_totals(self):
        for record in self:
            taxes = {line.box: line.tax for line in record.line_ids}
            record.amount_payable = taxes.get('84', 0.0) * 1000
            record.amount_refund = taxes.get('85', 0.0) * 1000
            record.amount_carried = taxes.get('86', 0.0) * 1000

    @api.depends('nature', 'amount_payable', 'amount_refund', 'origin_id.amount_payable', 'origin_id.amount_refund')
    def _compute_revision(self):
        for record in self:
            change = 0.0
            if record.nature == 'O' and record.origin_id:
                change = (record.amount_payable - record.amount_refund) \
                    - (record.origin_id.amount_payable - record.origin_id.amount_refund)
            record.revision_increase = max(change, 0.0)
            record.revision_decrease = max(-change, 0.0)

    # ------------------------------------------------------------------
    # The frame: periods, name, due date
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("VAT 65")

    @api.depends('date_from', 'date_to', 'period_type', 'nature')
    def _compute_name(self):
        for record in self:
            if not record.date_from:
                record.name = record._om_return_label()
                continue
            year = record.date_from.year
            if record.period_type == 'yearly':
                name = self.env._("VAT 65 %(year)s", year=year)
            elif record.period_type == 'quarterly':
                name = self.env._("VAT 65 %(year)s Q%(quarter)s", year=year,
                                  quarter=(record.date_from.month - 1) // 3 + 1)
            else:
                name = self.env._("VAT 65 %(year)s-%(month)02d", year=year, month=record.date_from.month)
            record.name = '%s (%s)' % (name, record.nature) if record.nature else name

    @api.model
    def _om_first_month(self, company):
        # calendar quarters and years
        return 1

    def _om_due_date(self, date_to):
        day = date_to + relativedelta(days=1)
        yearly = len(self) == 1 and self.period_type == 'yearly'
        return next_working_day(day.replace(month=2, day=25) if yearly else day.replace(day=20))

    def _om_overlap_domain(self):
        # a correction keeps the period of the return it corrects
        if self.nature:
            return [('id', '=', False)]
        return [('nature', '=', False)]

    @api.constrains('nature', 'origin_id')
    def _check_origin(self):
        for record in self:
            if bool(record.nature) != bool(record.origin_id):
                raise ValidationError(self.env._(
                    "A correction names the return it corrects; the first return of a period corrects none."))
            if record.origin_id and (record.origin_id.company_id != record.company_id
                                     or record.origin_id.date_from != record.date_from
                                     or record.origin_id.date_to != record.date_to):
                raise ValidationError(self.env._("A correction covers the period of the return it corrects."))

    @api.model
    def _om_default_report(self, company):
        return self.env.ref(TAX_REPORT, raise_if_not_found=False) or self.env['account.report']

    def _om_xlsx_filename(self):
        self.ensure_one()
        number = ''.join(char for char in (self.vat or '') if char.isalnum())
        return 'HU_65_%s_%s.xlsx' % (number or self.company_id.id, self.date_to.strftime('%Y%m'))

    def write(self, vals):
        result = super().write(vals)
        if {'refund_requested', 'refund_ground'} & set(vals):
            self.filtered(lambda record: record.state == 'draft' and record.compute_date)._om_refresh()
        return result

    # ------------------------------------------------------------------
    # Figures: the journal items of the taxes
    # ------------------------------------------------------------------

    def _hu_tax_items(self, date_from=None, date_to=None):
        self.ensure_one()
        return self.env['account.tax']._om_hu_tax_items(
            self.company_id, date_from or self.date_from, date_to or self.date_to)

    def _hu_entries(self, date_from=None, date_to=None):
        """[(line of the form, column, journal item, value in HUF)] of the books."""
        entries = []
        for (_move, tax), items in self._hu_tax_items(date_from, date_to).items():
            kind = tax.om_hu_vat_kind_used
            rate = int(tax.amount) if tax.amount == int(tax.amount) else None
            if not kind:
                continue
            if tax.type_tax_use == 'sale':
                entries += self._hu_sale_entries(kind, rate, items)
            else:
                entries += self._hu_purchase_entries(tax, kind, rate, items)
        return entries

    @api.model
    def _hu_sale_entries(self, kind, rate, items):
        entries = []
        lines = form65.sale_lines(kind, rate) or ()
        for line in lines:
            entries += [(line, 'base', item, -item.balance) for item in items['base']]
            if kind in ('domestic', 'special'):
                entries += [(line, 'tax', item, -item.balance) for item in items['tax']]
        return entries

    @api.model
    def _hu_purchase_entries(self, tax, kind, rate, items):
        lines = form65.purchase_lines(kind, rate)
        if not lines:
            return []
        payable, base_only, deductible = lines
        entries = [(line, 'base', item, item.balance) for line in base_only for item in items['base']]
        owed = items['tax'].filtered(lambda item: item.tax_repartition_line_id.factor_percent < 0)
        deducted = (items['tax'] - owed).filtered(lambda item: item.tax_repartition_line_id._om_hu_is_deductible())
        if payable:
            entries += [(payable, 'base', item, item.balance) for item in items['base']]
            entries += [(payable, 'tax', item, -item.balance) for item in owed]
        if not deductible or (tax.amount and not deducted):
            return entries
        # the base of the deducted part of the tax
        share = tax._om_hu_deductible_share()
        bases = [(item, item.balance * share) for item in items['base']]
        taxes = [(item, item.balance) for item in deducted]
        if deductible in DECREASE_LINES and sum(value for _item, value in taxes) < 0:
            entries += [('31', 'base', item, -value) for item, value in bases]
            entries += [('31', 'tax', item, -value) for item, value in taxes]
            if kind in ('domestic', 'asset'):
                entries += [('31', 'adjustment', item, -value) for item, value in taxes]
            return entries
        targets = [deductible, '77'] if kind in ('asset', 'eu_asset') else [deductible]
        for line in targets:
            entries += [(line, 'base', item, value) for item, value in bases]
            entries += [(line, 'tax', item, value) for item, value in taxes]
        if kind == 'reverse' and tax.amount:
            entries += [(deductible, 'adjustment', item, value) for item, value in taxes]
        return entries

    def _hu_previous_return(self):
        """The last return of the period just before this one."""
        self.ensure_one()
        return self.search([('company_id', '=', self.company_id.id),
                            ('date_to', '=', self.date_from - relativedelta(days=1))],
                           order='id desc', limit=1)

    def _om_books(self):
        """{line of the form: {field: value in thousand HUF}}."""
        self.ensure_one()
        sums = defaultdict(float)
        for line, column, _item, value in self._hu_entries():
            sums[(line, column)] += value
        books = {line: {COLUMNS[column]: thousands(sums.get((line, COLUMNS[column]), 0.0)) for column in columns}
                 for line, _section, columns in form65.LINES if line not in form65.TOTALS}
        books['82']['tax'] = self._hu_previous_return().amount_carried / 1000
        return books

    def action_compute(self):
        """Read the figures of the books into the lines. The adjustments and the figures changed by hand stay."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            context = {record._om_compute_key: True}
            books = record._om_books()
            existing = {line.box: line for line in record.line_ids}
            vals_list = []
            for sequence, (box, section, columns) in enumerate(form65.LINES, start=1):
                vals = {'sequence': sequence, 'section': section, 'is_input': box not in form65.TOTALS,
                        **{'has_%s' % field: column in columns for column, field in COLUMNS.items()},
                        **{'books_%s' % field: value for field, value in books.get(box, {}).items()}}
                if box in existing:
                    existing[box].with_context(**context).write(vals)
                else:
                    vals_list.append({'return_id': record.id, 'box': box, **vals})
            self.env[record._om_line_model].with_context(**context).create(vals_list)
            record._hu_load_invoices()
            record.with_context(**context).write({
                'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False})
            record._om_refresh()
            record._om_run_checks()
        return True

    def _om_refresh(self):
        """The figures of the lines: the books plus the adjustments, the figures changed by hand kept; the totals
        and the settlement follow them."""
        for record in self:
            context = {record._om_compute_key: True}
            lines = {line.box: line for line in record.line_ids}
            if not lines:
                continue
            adjusted = defaultdict(float)
            for adjustment in record.adjustment_ids:
                for field in FIGURES:
                    adjusted[(adjustment.line_id.id, field)] += adjustment[field]
            for line in record.line_ids.filtered('is_input'):
                vals = {}
                for field in FIGURES:
                    computed = line['books_%s' % field] + adjusted[(line.id, field)]
                    vals['computed_%s' % field] = computed
                    if not line.is_manual:
                        vals[field] = computed
                line.with_context(**context).write(vals)
            for box, vals in record._hu_totals(lines).items():
                lines[box].with_context(**context).write(
                    {**vals, **{'computed_%s' % field: value for field, value in vals.items()}})

    def _hu_totals(self, lines):
        """{line: {field: value}} of the totals of the form, in thousand HUF."""
        self.ensure_one()
        totals = {
            '36': {field: sum(lines[box][field] for box in form65.TOTAL_PAYABLE) for field in ('base', 'tax')},
            '76': {field: sum(lines[box][field] for box in form65.TOTAL_DEDUCTIBLE) for field in ('base', 'tax')},
        }
        difference = totals['36']['tax'] - totals['76']['tax'] - lines['82'].tax
        refund = -difference if difference < 0 and self._hu_refund_allowed(difference * 1000) else 0.0
        totals.update({
            '83': {'tax': difference},
            '84': {'tax': max(difference, 0.0)},
            '85': {'tax': refund},
            '86': {'tax': 0.0 if refund else max(-difference, 0.0)},
        })
        invoices = {sheet: {'base': 0.0, 'tax': 0.0} for sheet in ('02', '02K')}
        for partner in self._hu_partner_totals():
            for field in ('base', 'tax'):
                invoices[partner['sheet']][field] += partner[field]
        totals['105'], totals['106'] = invoices['02'], invoices['02K']
        totals['108'] = {field: invoices['02'][field] + invoices['02K'][field] for field in ('base', 'tax')}
        deducted = sum(lines[box].tax - lines[box].adjustment for box in ('64', '65', '66', '68')) \
            - lines['31'].adjustment
        totals['109'] = {'tax': deducted, 'adjustment': deducted - totals['108']['tax']}
        return totals

    def _hu_refund_allowed(self, difference):
        """Whether the negative difference (HUF) is reclaimed: asked for, and above the limit of the frequency
        except for the last return of a company that ends."""
        self.ensure_one()
        return bool(self.refund_requested and difference < 0 and (
            self.refund_ground == 'D' or -difference >= REFUND_LIMITS.get(self.period_type, 0.0)))

    def _om_differences(self):
        """The lines whose figures of the books changed since the return was computed."""
        self.ensure_one()
        stored = {line.box: line for line in self.line_ids}
        return [box for box, values in self._om_books().items()
                if box not in stored or any(stored[box]['books_%s' % field] != value
                                            for field, value in values.items())]

    def _om_result_line(self):
        return self.line_ids.filtered(lambda line: line.box == '83')[:1]

    # ------------------------------------------------------------------
    # Purchase invoices: the summary reports (2665M)
    # ------------------------------------------------------------------

    def _hu_load_invoices(self):
        """The invoices whose tax is deducted in the period, and the corrections received (sheets 02 and 02-K)."""
        self.ensure_one()
        Invoice = self.env['om.l10n.hu.vat.invoice'].with_context(**{self._om_compute_key: True})
        self.invoice_ids.with_context(**{self._om_compute_key: True}).unlink()
        Invoice.create(Invoice._hu_prepare(self))

    def _hu_partner_totals(self):
        """[{'number', 'partner', 'sheet', 'count', 'base', 'tax', 'deducted_5'...}] in thousand HUF: the main sheet
        of the summary report of each supplier. The rows of the original invoices (E) do not count."""
        self.ensure_one()
        result = []
        rows = self.invoice_ids.filtered(lambda row: row.row_type != 'E')
        for (number, sheet), group in rows.grouped(lambda row: (row.partner_number or '', row.sheet)).items():
            result.append({
                'number': number, 'partner': group[0].partner_id.name or '', 'sheet': sheet, 'count': len(group),
                **{field: thousands(sum(group.mapped(field)))
                   for field in ('base', 'tax', 'deducted_5', 'deducted_18', 'deducted_27')}})
        return sorted(result, key=lambda row: (row['number'], row['sheet']))

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_check_values(self):
        # the taxes without a line are checked below, with the lines of the form
        checks = [check for check in super()._om_check_values() if check['code'] != 'no_box']
        company = self.company_id

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        if self.nature:
            # a correction takes the documents entered after the return it corrects was filed
            in_period = set(self.env['account.move'].search(self._om_period_domain()).ids)
            checks = [check for check in checks
                      if not (check['code'] == 'after_filing' and check['move_id'] in in_period)]
        if company.currency_id.name != 'HUF':
            add('error', 'currency', self.env._("%(company)s keeps its books in %(currency)s: the return is in HUF, "
                                                "the figures "
                                       "cannot be read from the books.", company=company.name,
                                       currency=company.currency_id.name))
        if not self.nature and self.period_type != (company.om_tax_return_period or 'quarterly'):
            add('info', 'period', self.env._("The period of the return is not the tax return period of the company "
                                             "set in the "
                                    "Accounting settings."))
        for (move, tax), _items in self._hu_tax_items().items():
            kind = tax.om_hu_vat_kind_used
            rate = int(tax.amount) if tax.amount == int(tax.amount) else None
            known = kind and (form65.sale_lines if tax.type_tax_use == 'sale' else form65.purchase_lines)(kind, rate)
            if known is None or known is False:
                add('error', 'tax_line', self.env._("%(move)s: the tax %(tax)s has no line on the form. Set its VAT "
                                                    "Return (65) "
                                           "Line.", move=move.name, tax=tax.name), move)
        lines = {line.box: line for line in self.line_ids}
        if lines:
            self._hu_check_settlement(lines, add)
        for row in self.invoice_ids:
            if not row.number:
                add('error', 'invoice_number', self.env._("%(move)s: the number of the supplier's invoice is missing.",
                                                 move=row.move_id.name), row.move_id)
            if len(row.partner_number or '') != 8:
                add('error', 'partner_number', self.env._("%(partner)s: the Hungarian tax number is missing; the "
                                                          "summary report "
                                                 "(2665M) asks for its first eight digits.",
                                                 partner=row.partner_id.name or row.move_id.name),
                    row.move_id, row.partner_id)
        self._hu_check_frequency(add)
        # one message per document or partner
        seen, result = set(), []
        for check in checks:
            key = (check['code'], check['move_id'], check['partner_id'], check['message'])
            if key not in seen:
                seen.add(key)
                result.append(check)
        return result

    def _hu_check_settlement(self, lines, add):
        difference = lines['83'].tax * 1000
        if self.refund_requested:
            if difference >= 0:
                add('warning', 'refund', self.env._("No tax to reclaim in this period: line 83 is not negative."))
            elif not self._hu_refund_allowed(difference):
                add('warning', 'refund', self.env._(
                    "The amount is below the limit of %(limit)s HUF of section 186 of the VAT Act: it is carried "
                    "forward on line 86.", limit=self._hu_amount(REFUND_LIMITS[self.period_type])))
        previous = self._hu_previous_return()
        if not previous:
            add('info', 'previous', self.env._("No return of the previous period: enter line 82 by hand when a claim "
                                               "was carried "
                                      "forward."))
        elif lines['82'].tax * 1000 < previous.amount_carried and not self.claim_expired:
            add('error', 'carried', self.env._("Line 82 is lower than line 86 of the previous return: tick Expired "
                                               "Claim (82 a) "
                                      "when a part of the claim expired."))
        if lines['29'].tax or lines['04'].base:
            details = sum(lines[box].tax for box in ('51', '52', '53', '54', '103'))
            if lines['29'].tax and details < lines['29'].tax:
                add('info', 'reverse_details', self.env._("Domestic reverse charge: fill in lines 51 to 54 and 103 by "
                                                          "hand, and "
                                                 "lines 100 and 101 and sheets 07 and 08 on the form of NAV."))
            if lines['04'].base:
                add('info', 'reverse_sales', self.env._("Line 04: agricultural, steel and gas products sold under the "
                                                        "reverse "
                                               "charge are also detailed on lines 100 and 102 and sheet 07."))
        if abs(lines['109'].adjustment) > max(len(self.invoice_ids), 1):
            add('warning', 'summary', self.env._("The tax deducted on Hungarian purchases and the tax of the summary "
                                                 "reports "
                                        "differ by %(amount)s thousand HUF (line 109).",
                                        amount=self._hu_amount(lines['109'].adjustment)))

    def _hu_check_frequency(self, add):
        """The limits reached in the year that make the returns more frequent."""
        if self.period_type == 'monthly' or not self.date_to:
            return
        sums = defaultdict(float)
        for line, column, _item, value in self._hu_entries(self.date_from.replace(month=1), self.date_to):
            sums[(line, column)] += value
        tax = sum(sums[(line, 'tax')] for line in form65.TOTAL_PAYABLE) \
            - sum(sums[(line, 'tax')] for line in form65.TOTAL_DEDUCTIBLE)
        turnover = sum(sums[(line, 'base')] for line in form65.TURNOVER) \
            - sum(sums[(line, 'base')] for line in form65.TURNOVER_LESS)
        if tax >= MONTHLY_LIMIT:
            add('warning', 'monthly', self.env._("The tax of the year reached 1,000,000 HUF (%(amount)s HUF): the "
                                                 "returns become "
                                        "monthly.", amount=self._hu_amount(tax)))
        elif self.period_type == 'yearly' and (abs(tax) >= QUARTERLY_LIMIT or turnover > TURNOVER_LIMIT):
            add('warning', 'quarterly', self.env._("The tax of the year reached 250,000 HUF or the turnover is above "
                                                   "50,000,000 "
                                          "HUF: the returns become quarterly."))

    @api.model
    def _hu_amount(self, amount):
        return f'{amount:,.0f}'.replace(',', ' ')

    # ------------------------------------------------------------------
    # Working papers
    # ------------------------------------------------------------------

    def _hu_print_lines(self):
        """[(section label, lines)] of the printout: the lines with a figure, and the totals."""
        self.ensure_one()
        sections = dict(self.env['om.l10n.hu.vat.line']._fields['section']._description_selection(self.env))
        shown = self.line_ids.sorted('sequence').filtered(
            lambda line: not line.is_input or any(line[field] for field in FIGURES))
        return [(sections[section], lines) for section, lines in shown.grouped('section').items()]

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        filename = self._om_xlsx_filename()
        self.with_context(**{self._om_compute_key: True}).write({
            'xlsx_file': vat_xlsx.build(self, filename), 'xlsx_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_hu_vat.action_report_vat').report_action(self)


class OmL10nHuVatLine(models.Model):
    _name = 'om.l10n.hu.vat.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Hungarian VAT Return Line'
    _rec_names_search = ['box']

    return_id = fields.Many2one('om.l10n.hu.vat', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    box = fields.Char(string='Line', readonly=True)
    name = fields.Char(compute='_compute_name', required=False)
    section = fields.Selection(
        [('payable', 'Tax Payable (01 to 36)'), ('detail', 'Details of the Tax Payable (37 to 62)'),
         ('deductible', 'Deductible Tax (63 to 79)'), ('settlement', 'Settlement (82 to 86)'),
         ('information', 'Other Details (88 to 103)'), ('summary', 'Summary Reports (105 to 109)')], readonly=True)
    # the figures of the form, in thousand HUF: no amounts of the company currency
    base = fields.Float(string='Base (b)', digits=(16, 0), help="Thousand HUF.")
    tax = fields.Float(string='Tax (c)', digits=(16, 0), help="Thousand HUF.")
    adjustment = fields.Float(string='Of Which (a)', digits=(16, 0), help="Thousand HUF: the part of the tax named in "
                                                                          "the description.")
    computed_base = fields.Float(string='Base (Computed)', digits=(16, 0), readonly=True)
    computed_tax = fields.Float(string='Tax (Computed)', digits=(16, 0), readonly=True)
    computed_adjustment = fields.Float(string='Of Which (Computed)', digits=(16, 0), readonly=True)
    books_base = fields.Float(string='Base (Books)', digits=(16, 0), readonly=True)
    books_tax = fields.Float(string='Tax (Books)', digits=(16, 0), readonly=True)
    books_adjustment = fields.Float(string='Of Which (Books)', digits=(16, 0), readonly=True)
    difference = fields.Float(compute='_compute_difference', digits=(16, 0),
                              help="Figures of the line minus the computed figures, in thousand HUF.")
    origin_tax = fields.Float(
        string='Original (b)', compute='_compute_origin_tax', digits=(16, 0),
        help="Thousand HUF: the figure of the return corrected by this self-revision.")

    @api.depends('box')
    @api.depends_context('lang')
    def _compute_name(self):
        for line in self:
            label = form65.LABELS.get(line.box)
            line.name = self.env._(label) if label else line.box

    @api.depends('box', 'name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = '%s - %s' % (line.box, line.name)

    @api.depends('return_id.nature', 'return_id.origin_id.line_ids.tax')
    def _compute_origin_tax(self):
        for line in self:
            origin = line.return_id.origin_id if line.return_id.nature == 'O' else self.browse().return_id
            line.origin_tax = origin.line_ids.filtered(lambda other: other.box == line.box)[:1].tax

    @api.depends('is_input', 'books_base', 'books_tax', 'books_adjustment', 'box')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = line.is_input and line.box != '82' and any(
                line['books_%s' % field] for field in FIGURES)

    def action_open_items(self):
        self.ensure_one()
        items = self.env['account.move.line'].union(
            [item for box, _column, item, _value in self.return_id._hu_entries() if box == self.box])
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Line %(line)s", line=self.box),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }


class OmL10nHuVatAdjustment(models.Model):
    _name = 'om.l10n.hu.vat.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Hungarian VAT Return Adjustment'

    return_id = fields.Many2one('om.l10n.hu.vat', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.hu.vat.line', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")
    base = fields.Float(string='Base (b)', digits=(16, 0), help="Thousand HUF, added to the line; negative to reduce "
                                                                "it.")
    tax = fields.Float(string='Tax (c)', digits=(16, 0), help="Thousand HUF, added to the line; negative to reduce it.")
    adjustment = fields.Float(string='Of Which (a)', digits=(16, 0), help="Thousand HUF, added to column a of the "
                                                                          "line.")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nHuVatCheck(models.Model):
    _name = 'om.l10n.hu.vat.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Hungarian VAT Return Check'

    return_id = fields.Many2one('om.l10n.hu.vat', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')
