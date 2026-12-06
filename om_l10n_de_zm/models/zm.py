"""The German EC sales list (Zusammenfassende Meldung, § 18a UStG) on the tax return frame of om_account_tax_return:
one line per customer VAT ID and type of supply, read from the grids 41 (L), 21 (S) and 42 (D) of the German tax
report of l10n_de, and the CSV import file of the BZSt online portal."""
import io
import math
import zipfile
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

from . import bop_csv

TAX_REPORT = 'l10n_de.tax_report'
# the type of supply of the report -> the line of the German tax report whose grids give it
KIND_CODES = {'L': 'DE_41', 'S': 'DE_21', 'D': 'DE_42'}
# § 18a (1) UStG: quarterly filing while the supplies and triangular transactions stay at 50,000 EUR or less per
# quarter
QUARTER_LIMIT = 50000.0
GERMAN_CHARTS = ('de_skr03', 'de_skr04')


def whole_euros(amount):
    """An amount of the report: whole euros, the cents dropped. UNCONFIRMED: the portal asks for whole numbers; the
    cents are dropped rather than rounded."""
    return float(math.trunc(float_round(amount or 0.0, precision_digits=2)))


class OmL10nDeZm(models.Model):
    """The German EC sales list of a month or a quarter, on the tax return frame: one line per customer VAT ID and
    type of supply, adjustments and figures changed by hand kept on recompute, the checks of the period, the filing
    with the transfer ticket of the BZSt online portal."""
    _name = 'om.l10n.de.zm'
    _inherit = ['om.tax.return.mixin']
    _description = 'German EC Sales List (Zusammenfassende Meldung)'

    _om_line_model = 'om.l10n.de.zm.line'
    _om_adjustment_model = 'om.l10n.de.zm.adjustment'
    _om_check_model = 'om.l10n.de.zm.check'

    vat = fields.Char(string='VAT ID (USt-IdNr.)')
    period_type = fields.Selection(default=lambda self: self.env.company.om_de_zm_period or 'monthly')
    reference = fields.Char(string='Transfer Ticket',
                            help="The transfer ticket the BZSt online portal gives for the report sent.")
    date_due = fields.Date(help="The 25th day after the month or the quarter (§ 18a (1) UStG), moved to the next "
                                "working day after a Saturday or a Sunday. Public holidays are not taken into "
                                "account.")
    line_ids = fields.One2many('om.l10n.de.zm.line', 'return_id', string='Lines')
    adjustment_ids = fields.One2many('om.l10n.de.zm.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.de.zm.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    total_goods = fields.Monetary(string='Supplies (L)', compute='_compute_totals', store=True)
    total_services = fields.Monetary(string='Other Services (S)', compute='_compute_totals', store=True)
    total_triangular = fields.Monetary(string='Triangular Transactions (D)', compute='_compute_totals', store=True)
    line_count = fields.Integer(string='Report Lines', compute='_compute_totals', store=True)

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('line_ids.base', 'line_ids.kind')
    def _compute_totals(self):
        for record in self:
            totals = defaultdict(float)
            for line in record.line_ids:
                totals[line.kind] += line.base
            record.total_goods = totals['L']
            record.total_services = totals['S']
            record.total_triangular = totals['D']
            record.line_count = len(record.line_ids)

    # ------------------------------------------------------------------
    # The frame: periods, name, due date
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("ZM")

    @api.depends('date_from', 'date_to', 'period_type')
    def _compute_name(self):
        for record in self:
            if not record.date_from:
                record.name = record._om_return_label()
            elif record.period_type == 'quarterly':
                record.name = self.env._("ZM %(year)s Q%(quarter)s", year=record.date_from.year,
                                         quarter=(record.date_from.month - 1) // 3 + 1)
            else:
                record.name = self.env._("ZM %(year)s-%(month)02d", year=record.date_from.year,
                                         month=record.date_from.month)

    @api.model
    def _om_first_month(self, company):
        # calendar quarters
        return 1

    @api.model
    def _default_date_from(self):
        company = self.env.company
        period_type = company.om_de_zm_period or 'monthly'
        current = self._om_period_start(company, fields.Date.context_today(self), period_type)
        return self._om_period_start(company, current - relativedelta(days=1), period_type)

    @api.model
    def _om_due_date(self, date_to):
        due = date_to + relativedelta(days=25)
        while due.weekday() >= 5:
            due += relativedelta(days=1)
        return due

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        super()._check_period()
        for record in self:
            if record.period_type == 'yearly':
                raise ValidationError(self.env._("An EC sales list is monthly or quarterly."))

    @api.model
    def _om_default_report(self, company):
        return self.env.ref(TAX_REPORT, raise_if_not_found=False) or self.env['account.report']

    def _om_report_tags(self):
        """The grids of the report: 41, 21 and 42 only."""
        report = self._om_report()
        country = report.country_id or self.company_id.account_fiscal_country_id
        Tag = self.env['account.account.tag']
        return Tag.union([Tag._get_tax_tags(expression.formula, country.id)
                          for report_line in self._zm_report_lines().values()
                          for expression in report_line.expression_ids if expression.engine == 'tax_tags'])

    def _zm_report_lines(self):
        """{type of supply: line of the German tax report}."""
        report = self._om_report()
        lines = {}
        for kind, code in KIND_CODES.items():
            report_line = report.line_ids.filtered(lambda line: line.code == code)[:1]
            if report_line:
                lines[kind] = report_line
        return lines

    def _om_xlsx_filename(self):
        self.ensure_one()
        number = ''.join(char for char in (self.company_id.vat or '') if char.isalnum())
        return 'ZM_%s_%s.xlsx' % (number or self.company_id.id, self.date_to.strftime('%Y%m'))

    # ------------------------------------------------------------------
    # Figures: the customers of the period
    # ------------------------------------------------------------------

    def _zm_items(self):
        """[(type, journal item, value)] of the period: the items carrying the grids 41, 21 and 42."""
        self.ensure_one()
        evaluator = self._om_evaluator()
        found = []
        for kind, report_line in self._zm_report_lines().items():
            found += [(kind, item, value) for item, _column, value in self._om_box_items(report_line, evaluator)]
        return found

    def _zm_key(self, partner, kind):
        code, number = bop_csv.split_vat(partner.vat, partner.country_id.code)
        return (code, number, kind, partner.id)

    def _zm_books(self):
        """{(country code, VAT ID, type, partner id): (partner, amount)} of the books for the period, the amounts in
        whole euros."""
        self.ensure_one()
        amounts = defaultdict(float)
        partners = {}
        for kind, item, value in self._zm_items():
            partner = item.move_id.commercial_partner_id or item.partner_id.commercial_partner_id
            key = self._zm_key(partner, kind)
            amounts[key] += value
            partners[key] = partner
        return {key: (partners[key], whole_euros(amount)) for key, amount in amounts.items()}

    def action_compute(self):
        """Read the customers of the period. The adjustments and the figures changed by hand stay."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the return to draft to compute it again."))
            if not record._zm_report_lines():
                raise UserError(self.env._("The German tax report of the localization (l10n_de) is missing."))
            context = {record._om_compute_key: True}
            existing = {line._zm_line_key(): line for line in record.line_ids}
            report_lines = record._zm_report_lines()
            vals_list = []
            books = record._zm_books()
            for sequence, (key, (partner, amount)) in enumerate(
                    sorted(books.items(), key=lambda item: ('LSD'.index(item[0][2]), item[0][0], item[0][1],
                                                            item[1][0].name or '')), start=1):
                code, number, kind, _partner_id = key
                vals = {'sequence': sequence, 'books_base': amount, 'has_base': True, 'is_input': True}
                if key in existing:
                    existing.pop(key).with_context(**context).write(vals)
                else:
                    vals_list.append({
                        **vals, 'return_id': record.id, 'partner_id': partner.id, 'kind': kind,
                        'country_code': code, 'vat_number': number, 'box': kind,
                        'name': partner.display_name or self.env._("No partner"),
                        'report_line_id': report_lines[kind].id,
                    })
            self.env[record._om_line_model].with_context(**context).create(vals_list)
            # customers no longer in the books: kept when changed by hand or adjusted, at zero from the books
            for line in existing.values():
                if line.is_manual or line.adjustment_ids:
                    line.with_context(**context).write({'books_base': 0.0})
                else:
                    line.with_context(**context).unlink()
            record.with_context(**context).write({
                'compute_date': fields.Datetime.now(), 'xlsx_file': False, 'xlsx_filename': False})
            record._om_refresh()
            record._om_run_checks()
        return True

    def _om_refresh(self):
        """The figures of the lines: the books plus the adjustments, the figures changed by hand kept."""
        for record in self:
            context = {record._om_compute_key: True}
            adjusted = defaultdict(float)
            for adjustment in record.adjustment_ids:
                adjusted[adjustment.line_id.id] += adjustment.base
            for line in record.line_ids:
                computed = whole_euros(line.books_base + adjusted[line.id])
                vals = {'computed_base': computed}
                if not line.is_manual:
                    vals['base'] = computed
                line.with_context(**context).write(vals)

    def _om_differences(self):
        """The lines whose figures of the books changed since the return was computed."""
        self.ensure_one()
        stored = {line._zm_line_key(): line for line in self.line_ids}
        changed = []
        books = self._zm_books()
        for key, (partner, amount) in books.items():
            line = stored.pop(key, None)
            if not line or not self.currency_id.is_zero(line.books_base - amount):
                changed.append('%s %s%s' % (key[2], key[0], key[1]))
        changed += ['%s %s%s' % (line.kind, line.country_code or '', line.vat_number or '')
                    for line in stored.values() if not self.currency_id.is_zero(line.books_base)]
        return changed

    def _om_result_line(self):
        return self.env[self._om_line_model]

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_check_values(self):
        checks = [check for check in super()._om_check_values() if check['code'] != 'no_box']
        company = self.company_id
        _ = self.env._

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        if company.vat and not company.vat.upper().startswith('DE'):
            add('warning', 'company_vat_de', _("The VAT ID %(vat)s of %(company)s is not a German one: the EC sales list "
                                               "is filed with the German VAT ID.", vat=company.vat,
                                               company=company.name), partner=company.partner_id)
        if (company.root_id.chart_template or '') not in GERMAN_CHARTS:
            add('error', 'german_chart', _("%(company)s does not keep its books on a German chart of accounts (SKR03, "
                                           "SKR04): the lines come from its tax grids.", company=company.name))
        messages = {
            'country': _("%(partner)s: %(vat)s is not the VAT ID of another EU country."),
            'vat': _("%(partner)s: the VAT ID %(vat)s is missing or not valid (2 to 12 letters and digits after the "
                     "country code)."),
            'xi': _("%(partner)s: a Northern Ireland VAT ID (XI) is reported for supplies of goods only."),
        }
        for line in self.line_ids:
            if line.currency_id.is_zero(line.base):
                continue
            problem = bop_csv.line_problem(line.country_code or '', line.vat_number or '', line.kind)
            if problem in messages:
                add('error', 'line_%s' % problem, messages[problem] % {
                    'partner': line.name, 'vat': (line.country_code or '') + (line.vat_number or '')},
                    partner=line.partner_id)
            if line.base < 0:
                add('info', 'negative', _("%(partner)s: negative amount (credit notes larger than the supplies of the "
                                          "period).", partner=line.name), partner=line.partner_id)
        if self.period_type == 'quarterly':
            for month_end, total in self._zm_quarter_totals():
                if total > QUARTER_LIMIT:
                    add('warning', 'quarter_limit', _(
                        "The supplies and triangular transactions reach %(total)s by %(date)s, above 50,000 EUR: the "
                        "EC sales list is monthly from that month on (§ 18a (1) UStG).",
                        total=self._zm_money(total), date=month_end.strftime('%d.%m.%Y')))
                    break
        # the lines against the grids of the books (the VAT advance return shows the same grids)
        books = defaultdict(float)
        for kind, _item, value in self._zm_items():
            books[kind] += value
        totals = {'L': self.total_goods, 'S': self.total_services, 'D': self.total_triangular}
        for kind, code in KIND_CODES.items():
            # one euro of cents dropped per line at most
            lines = len(self.line_ids.filtered(lambda line: line.kind == kind))
            if abs(totals[kind] - books[kind]) > max(lines, 1):
                add('warning', 'books_%s' % kind.lower(), _(
                    "Type %(kind)s: the lines add up to %(lines)s, the grid %(grid)s of the books to %(books)s.",
                    kind=kind, lines=self._zm_money(totals[kind]), grid=code.split('_')[1],
                    books=self._zm_money(books[kind])))
        return checks

    def _zm_quarter_totals(self):
        """[(end of month, supplies and triangular transactions from the start of the quarter)] month by month."""
        self.ensure_one()
        result = []
        total = 0.0
        items = [(kind, item, value) for kind, item, value in self._zm_items() if kind in ('L', 'D')]
        for months in range(1, 4):
            month_end = self.date_from + relativedelta(months=months, days=-1)
            month_start = month_end.replace(day=1)
            total += sum(value for _kind, item, value in items if month_start <= item.date <= month_end)
            result.append((month_end, total))
        return result

    def _zm_money(self, amount):
        return '{:,.0f} EUR'.format(amount).replace(',', '.')

    # ------------------------------------------------------------------
    # The CSV file of the BZSt online portal, Excel and PDF
    # ------------------------------------------------------------------

    def _zm_csv_files(self):
        self.ensure_one()
        problems = []
        rows = []
        for line in self.line_ids:
            if self.currency_id.is_zero(line.base):
                continue
            problem = bop_csv.line_problem(line.country_code or '', line.vat_number or '', line.kind)
            if problem:
                problems.append('%s (%s%s)' % (line.name, line.country_code or '', line.vat_number or ''))
            rows.append((line.country_code, line.vat_number, line.base, line.kind))
        if problems:
            raise UserError(self.env._("These lines would be refused by the BZSt online portal; fix the VAT IDs "
                                       "first:\n%(lines)s", lines='\n'.join(problems)))
        if not rows:
            raise UserError(self.env._("No line to report in this period."))
        return bop_csv.build_files(rows)

    def action_export_csv(self):
        """The CSV import file of the BZSt online portal; several files of 1,000 lines in a ZIP when needed."""
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        files = self._zm_csv_files()
        stem = 'ZM_%s_%s' % (''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or 'report',
                             self.date_to.strftime('%Y%m'))
        if len(files) == 1:
            name, raw, mimetype = stem + '.csv', files[0], 'text/csv'
        else:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
                for index, content in enumerate(files, start=1):
                    archive.writestr('%s_%d.csv' % (stem, index), content)
            name, raw, mimetype = stem + '.zip', buffer.getvalue(), 'application/zip'
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': raw, 'res_model': self._name, 'res_id': self.id,
            'mimetype': mimetype,
        })
        self.message_post(body=self.env._("CSV file %(name)s exported.", name=name), attachment_ids=attachment.ids)
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def _om_box_items(self, report_line, evaluator=None):
        if self.env.context.get('om_zm_no_items'):
            # the working papers list the items customer by customer (see _om_export_data)
            return []
        return super()._om_box_items(report_line, evaluator)

    def _om_export_data(self):
        data = super(OmL10nDeZm, self.with_context(om_zm_no_items=True))._om_export_data()
        _ = self.env._
        by_line = defaultdict(list)
        for kind, item, value in self._zm_items():
            partner = item.move_id.commercial_partner_id or item.partner_id.commercial_partner_id
            by_line[(kind, partner.id)].append((item, value))
        boxes, details = [], []
        for line in self.line_ids.sorted('sequence'):
            vat = (line.country_code or '') + (line.vat_number or '')
            boxes.append({'box': line.kind, 'name': '%s - %s' % (vat, line.name), 'level': 0, 'section': False,
                          'manual': line.is_manual, 'note': line.note or '', 'base': line.base, 'tax': None,
                          'adjustment': None})
            for item, value in by_line[(line.kind, line.partner_id.id)]:
                details.append({
                    'box': line.kind, 'column': 'base', 'date': item.date, 'move': item.move_id.name,
                    'ref': item.move_id.ref or '', 'partner': line.name, 'vat': vat, 'label': item.name or '',
                    'account': item.account_id.code or '', 'value': value,
                })
        columns = {'base': _("Amount (EUR)")}
        data.update(boxes=boxes, details=details, columns=['base'])
        data['labels'].update(columns=columns, base=columns['base'], box=_("Type"), vat=_("VAT ID"),
                              reference=_("Transfer Ticket"), sheet_return=_("EC Sales List"))
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_de_zm.action_report_zm').report_action(self)


class OmL10nDeZmLine(models.Model):
    _name = 'om.l10n.de.zm.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'German EC Sales List Line'
    _order = 'return_id, sequence, id'

    return_id = fields.Many2one('om.l10n.de.zm', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    partner_id = fields.Many2one('res.partner', string='Customer', readonly=True, ondelete='restrict')
    kind = fields.Selection([('L', 'L - Intra-Community supply'), ('S', 'S - Other service'),
                             ('D', 'D - Triangular transaction')], string='Type', required=True, readonly=True)
    country_code = fields.Char(string='Country Code', readonly=True)
    vat_number = fields.Char(string='VAT ID', readonly=True, help="Without the country code.")
    box = fields.Char(string='Type Code')
    base = fields.Monetary(string='Amount (EUR)', help="Whole euros; negative when the credit notes are larger.")
    adjustment_ids = fields.One2many('om.l10n.de.zm.adjustment', 'line_id', string='Adjustments')

    def _zm_line_key(self):
        self.ensure_one()
        return (self.country_code or '', self.vat_number or '', self.kind, self.partner_id.id)

    def _zm_items(self, evaluator=None):
        """[(journal item, column, value)] of the grid of the line, for its customer."""
        self.ensure_one()
        found = self.return_id._om_box_items(self.report_line_id, evaluator)
        partner = self.partner_id
        return [(item, column, value) for item, column, value in found
                if (item.move_id.commercial_partner_id or item.partner_id.commercial_partner_id) == partner]

    def action_open_items(self):
        self.ensure_one()
        items = self.env['account.move.line'].union([item for item, _column, _value in self._zm_items()])
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }


class OmL10nDeZmAdjustment(models.Model):
    _name = 'om.l10n.de.zm.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'German EC Sales List Adjustment'

    return_id = fields.Many2one('om.l10n.de.zm', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.de.zm.line', string='Line', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id)]")
    base = fields.Monetary(string='Amount (EUR)', help="Added to the line; negative to reduce it.")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nDeZmCheck(models.Model):
    _name = 'om.l10n.de.zm.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'German EC Sales List Check'

    return_id = fields.Many2one('om.l10n.de.zm', string='Return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')
