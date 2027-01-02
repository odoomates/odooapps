"""The Hungarian recapitulative statement (form A60) on the tax return frame of om_account_tax_return: one line per
partner and kind of transaction of the trade with other EU Member States, in thousand HUF, read from the taxes of the
period and compared with the VAT return (form 65)."""
import io
from collections import defaultdict

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes

from odoo.addons.om_l10n_hu_vat.models.form65 import thousands
from odoo.addons.om_l10n_hu_vat.models.hu_calendar import next_working_day

SHEETS = [('01', '01 - Goods supplied'), ('02', '02 - Goods acquired'), ('03', '03 - Services supplied'),
          ('04', '04 - Services received')]
# what a tax is on the VAT return -> (sheet, mark)
SALES = {'eu_goods': ('01', ''), 'eu_goods_represented': ('01', 'K'), 'eu_vehicle': ('01', ''),
         'eu_intermediary': ('01', 'B'), 'eu_service': ('03', '')}
PURCHASES = {'eu_goods': ('02', ''), 'eu_goods_represented': ('02', 'K'), 'eu_asset': ('02', ''),
             'eu_vehicle': ('02', ''), 'eu_excise': ('02', ''), 'eu_exempt': ('02', ''),
             'eu_intermediary': ('02', 'B'), 'eu_final': ('02', 'C'), 'eu_service': ('04', '')}
# grids of the Hungarian tax report that give another mark
MARK_TAGS = {'A60R': 'R', 'A60K_P': 'K', 'A60R_P': 'K', 'A60V_P': 'V'}
# the country codes of the guide of the form
EU_CODES = ('AT', 'BE', 'BG', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'EL', 'NL', 'HR', 'IE', 'XI', 'PL', 'LV', 'LT', 'LU',
            'MT', 'DE', 'IT', 'PT', 'RO', 'ES', 'SE', 'SK', 'SI')
# section 7 of the guide: above this amount in a quarter, for supplies or for acquisitions, the statement is monthly
QUARTER_LIMIT = 50000.0
# "0": the VAT number of the partner is not known, on the sheets of purchases
UNKNOWN = '0'


def split_vat(vat, country_code=''):
    """(country code, number without the country code); the country of the partner when the VAT number has no
    prefix. Greece is EL in VAT numbers."""
    value = ''.join(char for char in (vat or '').upper() if char.isalnum())
    if len(value) > 2 and value[:2].isalpha():
        code, number = value[:2], value[2:]
    else:
        code, number = (country_code or '').upper(), value
    return ('EL' if code == 'GR' else code), number


class OmL10nHuA60(models.Model):
    """A recapitulative statement of a month or a quarter. Nothing is sent from Odoo: the lines are entered on the
    form of NAV, then the statement is marked as filed."""
    _name = 'om.l10n.hu.a60'
    _inherit = ['om.tax.return.mixin']
    _description = 'Hungarian Recapitulative Statement (A60)'

    _om_line_model = 'om.l10n.hu.a60.line'
    _om_adjustment_model = 'om.l10n.hu.a60.adjustment'
    _om_check_model = 'om.l10n.hu.a60.check'

    vat = fields.Char(string='Tax Number')
    reference = fields.Char(string='NAV Receipt Number', help="The number NAV gives to the statement received.")
    period_type = fields.Selection(default=lambda self: self._default_period_type())
    date_due = fields.Date(help="The 20th of the month after the period, moved to the next working day after a weekend "
                                "or a public holiday.")
    origin_id = fields.Many2one(
        'om.l10n.hu.a60', string='Statement Corrected', ondelete='restrict', index='btree_not_null',
        domain="[('company_id', '=', company_id), ('date_from', '=', date_from), ('date_to', '=', date_to), "
               "('id', '!=', id)]",
        help="Set on a correction: the Excel file and the PDF list only the lines to delete (T) and the new ones (U).")
    line_ids = fields.One2many('om.l10n.hu.a60.line', 'return_id', string='Lines')
    adjustment_ids = fields.One2many('om.l10n.hu.a60.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.hu.a60.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    total_goods_out = fields.Monetary(string='Goods Supplied (01)', compute='_compute_totals', store=True)
    total_goods_in = fields.Monetary(string='Goods Acquired (02)', compute='_compute_totals', store=True)
    total_services_out = fields.Monetary(string='Services Supplied (03)', compute='_compute_totals', store=True)
    total_services_in = fields.Monetary(string='Services Received (04)', compute='_compute_totals', store=True)

    @api.model
    def _default_period_type(self):
        period = self.env.company.om_tax_return_period
        return period if period in ('monthly', 'quarterly') else 'quarterly'

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('line_ids.base', 'line_ids.sheet')
    def _compute_totals(self):
        for record in self:
            totals = defaultdict(float)
            for line in record.line_ids:
                totals[line.sheet] += line.base * 1000
            record.total_goods_out = totals['01']
            record.total_goods_in = totals['02']
            record.total_services_out = totals['03']
            record.total_services_in = totals['04']

    # ------------------------------------------------------------------
    # The frame: periods, name, due date
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("A60")

    @api.depends('date_from', 'date_to', 'period_type', 'origin_id')
    def _compute_name(self):
        for record in self:
            if not record.date_from:
                record.name = record._om_return_label()
                continue
            if record.period_type == 'quarterly':
                name = self.env._("A60 %(year)s Q%(quarter)s", year=record.date_from.year,
                                  quarter=(record.date_from.month - 1) // 3 + 1)
            else:
                name = self.env._("A60 %(year)s-%(month)02d", year=record.date_from.year,
                                  month=record.date_from.month)
            record.name = self.env._("%(name)s (correction)", name=name) if record.origin_id else name

    @api.model
    def _om_first_month(self, company):
        # calendar quarters
        return 1

    @api.model
    def _default_date_from(self):
        company = self.env.company
        period_type = self._default_period_type()
        current = self._om_period_start(company, fields.Date.context_today(self), period_type)
        return self._om_period_start(company, current - relativedelta(days=1), period_type)

    @api.model
    def _om_due_date(self, date_to):
        return next_working_day((date_to + relativedelta(days=1)).replace(day=20))

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        result = super()._check_period()
        for record in self:
            if record.period_type == 'yearly':
                raise ValidationError(self.env._("A recapitulative statement is monthly or quarterly."))
        return result

    def _om_overlap_domain(self):
        if self.origin_id:
            return [('id', '=', False)]
        return [('origin_id', '=', False)]

    @api.constrains('origin_id')
    def _check_origin(self):
        for record in self.filtered('origin_id'):
            origin = record.origin_id
            if (origin.company_id, origin.date_from, origin.date_to) != (
                    record.company_id, record.date_from, record.date_to):
                raise ValidationError(self.env._("A correction covers the period of the statement it corrects."))

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('l10n_hu.tax_report', raise_if_not_found=False) or self.env['account.report']

    def _om_xlsx_filename(self):
        self.ensure_one()
        number = ''.join(char for char in (self.vat or '') if char.isalnum())
        return 'HU_A60_%s_%s.xlsx' % (number or self.company_id.id, self.date_to.strftime('%Y%m'))

    # ------------------------------------------------------------------
    # Figures: the partners of the period
    # ------------------------------------------------------------------

    @api.model
    def _hu_sheet(self, tax):
        """(sheet, mark) of a tax, or None when it is not in the statement."""
        sale = tax.type_tax_use == 'sale'
        found = (SALES if sale else PURCHASES).get(tax.om_hu_vat_kind_used)
        if not found:
            return None
        sheet, mark = found
        if sheet in ('01', '02'):
            names = tax._om_hu_tag_names()
            mark = next((other for tag, other in MARK_TAGS.items() if tag in names
                         and tag.endswith('_P') != sale), mark)
        return sheet, mark

    def _hu_items(self, date_from=None, date_to=None):
        """[(line key, journal item, value in HUF)] of the period."""
        self.ensure_one()
        found = []
        groups = self.env['account.tax']._om_hu_tax_items(
            self.company_id, date_from or self.date_from, date_to or self.date_to)
        for (move, tax), items in groups.items():
            sheet = self._hu_sheet(tax)
            if not sheet:
                continue
            partner = move.commercial_partner_id or items['base'].partner_id.commercial_partner_id[:1]
            if tax.om_hu_vat_kind_used == 'eu_vehicle' and tax.type_tax_use == 'sale' and not partner.vat:
                # sold to a person who is not taxable: line 47 of the VAT return, not in the statement
                continue
            sign = -1 if tax.type_tax_use == 'sale' else 1
            key = self._hu_key(partner, *sheet)
            found += [(key, item, sign * item.balance) for item in items['base']]
        return found

    @api.model
    def _hu_key(self, partner, sheet, mark):
        """(sheet, mark, country code, VAT number, partner id): the partner only when its number is missing on a
        sheet that needs one; the unknown suppliers of a country are on one line."""
        code, number = split_vat(partner.vat, partner.country_id.code)
        if number:
            return (sheet, mark, code, number, 0)
        if sheet in ('02', '04'):
            return (sheet, mark, code, UNKNOWN, 0)
        return (sheet, mark, code, '', partner.id)

    def _hu_books(self):
        """{line key: (partners, thousand HUF)} of the books."""
        amounts = defaultdict(float)
        partners = defaultdict(lambda: self.env['res.partner'])
        for key, item, value in self._hu_items():
            amounts[key] += value
            partners[key] |= item.move_id.commercial_partner_id or item.partner_id.commercial_partner_id
        return {key: (partners[key], thousands(amount)) for key, amount in amounts.items()}

    def action_compute(self):
        """Read the partners of the period. The adjustments and the figures changed by hand stay."""
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._("Reset the statement to draft to compute it again."))
            context = {record._om_compute_key: True}
            existing = {line._hu_line_key(): line for line in record.line_ids}
            vals_list = []
            for sequence, (key, (partners, amount)) in enumerate(sorted(record._hu_books().items()), start=1):
                sheet, mark, code, number, _partner_id = key
                vals = {'sequence': sequence, 'books_base': amount, 'has_base': True, 'is_input': True}
                if key in existing:
                    existing.pop(key).with_context(**context).write(vals)
                else:
                    vals_list.append({
                        **vals, 'return_id': record.id, 'partner_id': partners[:1].id, 'sheet': sheet,
                        'mark': mark or False, 'country_code': code, 'vat_number': number, 'box': sheet,
                        'name': partners[:1].display_name or self.env._("No partner")})
            self.env[record._om_line_model].with_context(**context).create(vals_list)
            # partners no longer in the books: kept when changed by hand or adjusted, at zero from the books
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
        for record in self:
            context = {record._om_compute_key: True}
            adjusted = defaultdict(float)
            for adjustment in record.adjustment_ids:
                adjusted[adjustment.line_id.id] += adjustment.base
            for line in record.line_ids:
                computed = line.books_base + adjusted[line.id]
                vals = {'computed_base': computed}
                if not line.is_manual:
                    vals['base'] = computed
                line.with_context(**context).write(vals)

    def _om_differences(self):
        self.ensure_one()
        stored = {line._hu_line_key(): line.books_base for line in self.line_ids}
        books = {key: amount for key, (_partners, amount) in self._hu_books().items()}
        return ['%s %s%s' % (key[0], key[2], key[3]) for key in sorted(stored.keys() | books.keys())
                if stored.get(key, 0.0) != books.get(key, 0.0)]

    def _om_result_line(self):
        return self.env[self._om_line_model]

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_check_values(self):
        checks = [check for check in super()._om_check_values()
                  if check['code'] not in ('no_box', 'refund_origin', 'tax_closing')]

        def add(severity, code, message, partner=None):
            checks.append({'severity': severity, 'code': code, 'message': message, 'move_id': False,
                           'partner_id': partner.id if partner else False})

        if self.origin_id:
            in_period = set(self.env['account.move'].search(self._om_period_domain()).ids)
            checks = [check for check in checks
                      if not (check['code'] == 'after_filing' and check['move_id'] in in_period)]
        if self.company_id.currency_id.name != 'HUF':
            add('error', 'currency', self.env._("%(company)s does not keep its books in HUF: the figures cannot be "
                                                "read from the "
                                       "books.", company=self.company_id.name))
        for line in self.line_ids:
            if not line.base:
                continue
            if line.country_code not in EU_CODES:
                add('error', 'country', self.env._("%(partner)s: %(vat)s is not the VAT number of another EU Member "
                                                   "State.",
                                          partner=line.name, vat=(line.country_code or '') + (line.vat_number or '')),
                    line.partner_id)
            elif not line.vat_number:
                add('error', 'vat', self.env._("%(partner)s: the EU VAT number is missing.", partner=line.name),
                    line.partner_id)
            elif line.vat_number == UNKNOWN:
                add('warning', 'vat_unknown', self.env._("%(partner)s: the EU VAT number is not known, the line shows "
                                                         "0.",
                                                partner=line.name), line.partner_id)
            elif line.partner_id and not self._hu_vat_is_valid(line):
                add('warning', 'vat_invalid', self.env._("%(partner)s: %(vat)s does not look like a VAT number of "
                                                         "that country.",
                                                partner=line.name, vat=line.country_code + line.vat_number),
                    line.partner_id)
            if line.sheet in ('03', '04') and line.country_code == 'XI':
                add('error', 'northern_ireland', self.env._("%(partner)s: Northern Ireland (XI) belongs to the EU for "
                                                            "goods only.",
                                                   partner=line.name), line.partner_id)
        self._hu_check_quarter(add)
        self._hu_check_vat_return(add)
        return checks

    @api.model
    def _hu_vat_is_valid(self, line):
        """Whether the number follows the rules of its country (no request to VIES)."""
        vat = line.country_code + line.vat_number
        code = 'GR' if line.country_code == 'EL' else line.country_code
        country = self.env['res.country'].search([('code', '=', code)], limit=1)
        return bool(self.env['res.partner']._run_vat_checks(country, vat, validation='setnull')[0])

    def _hu_check_quarter(self, add):
        """A quarterly statement becomes monthly when the goods supplied or acquired exceed 50,000 EUR."""
        euro = self.env.ref('base.EUR', raise_if_not_found=False)
        if self.period_type != 'quarterly' or not euro:
            return
        limit = euro._convert(QUARTER_LIMIT, self.company_id.currency_id, self.company_id, self.date_to)
        totals = defaultdict(float)
        for key, _item, value in self._hu_items():
            totals[key[0]] += value
        if limit and max(totals['01'], totals['02']) > limit:
            add('warning', 'quarter_limit', self.env._(
                "The goods supplied or acquired in the quarter exceed 50,000 EUR (%(limit)s HUF at the rate of the "
                "company): the statement is monthly, the first one from the start of the quarter to the end of the "
                "month "
                "of the excess.", limit=self._hu_amount(limit)))

    def _hu_vat_figures(self):
        """{sheet or (sheet, marks): thousand HUF} of form 65 for the same period, None when its returns are not
        there."""
        self.ensure_one()
        returns = self.env['om.l10n.hu.vat'].search([
            ('company_id', '=', self.company_id.id), ('date_from', '>=', self.date_from),
            ('date_to', '<=', self.date_to), ('compute_date', '!=', False)], order='id')
        # the last return of each period
        latest = {vat_return.date_from: vat_return for vat_return in returns}.values()
        days = sum((vat_return.date_to - vat_return.date_from).days + 1 for vat_return in latest)
        if days != (self.date_to - self.date_from).days + 1:
            return None
        base = defaultdict(float)
        for vat_return in latest:
            for line in vat_return.line_ids:
                base[line.box] += line.base
        return {
            ('01', ''): base['02'] + base['03'] - base['47'] + base['89'],
            ('01', 'B'): base['89'],
            ('01', 'KR'): base['57'] + base['58'],
            ('02', ''): sum(base[box] for box in ('11', '12', '13', '14', '15', '16', '88', '112')) - base['48'],
            ('02', 'B'): base['88'],
            ('03', ''): base['92'],
            ('04', ''): base['18'],
        }

    def _hu_check_vat_return(self, add):
        figures = self._hu_vat_figures()
        if figures is None:
            add('info', 'vat_return', self.env._("No computed VAT return (65) covers the period: the statement is not "
                                                 "compared "
                                        "with it."))
            return
        for (sheet, marks), amount in figures.items():
            lines = self.line_ids.filtered(lambda line, sheet=sheet, marks=marks: line.sheet == sheet and (
                not marks or (line.mark or ' ') in marks))
            total = sum(lines.mapped('base'))
            # each line is rounded to the thousand, on both forms
            if abs(total - amount) > max(len(lines), 1):
                add('warning', 'difference_%s%s' % (sheet, marks), self.env._(
                    "Sheet %(sheet)s%(marks)s: %(total)s thousand HUF, %(amount)s on the VAT return (65).", sheet=sheet,
                    marks=' (%s)' % '/'.join(marks) if marks else '', total=self._hu_amount(total),
                    amount=self._hu_amount(amount)))

    @api.model
    def _hu_amount(self, amount):
        return f'{amount:,.0f}'.replace(',', ' ')

    # ------------------------------------------------------------------
    # Rows to enter: the whole statement, or the changes of a correction
    # ------------------------------------------------------------------

    def _hu_rows(self):
        """[{'sheet', 'code', 'number', 'name', 'base', 'mark', 'change', 'reasons'}] to enter on the form. A
        correction shows the lines to delete (T, with the code of the reason: 1 VAT number, 2 amount) and the new ones
        (U), never the lines that stay."""
        self.ensure_one()

        def row(line, change='', reasons=''):
            return {'sheet': line.sheet, 'code': line.country_code or '', 'number': line.vat_number or '',
                    'name': line.name, 'base': line.base, 'mark': line.mark or '', 'change': change,
                    'reasons': reasons}

        current = self.line_ids.filtered('base').sorted('sequence')
        if not self.origin_id:
            return [row(line) for line in current]
        new = {line._hu_line_key(): line for line in current}
        rows = []
        for old in self.origin_id.line_ids.filtered('base').sorted('sequence'):
            line = new.pop(old._hu_line_key(), None)
            if line and line.base == old.base:
                continue
            reasons = '2'
            if not line:
                # the same partner with another number
                line = next((other for other in new.values() if other.partner_id == old.partner_id
                             and (other.sheet, other.mark) == (old.sheet, old.mark)), None)
                if line:
                    new.pop(line._hu_line_key())
                    reasons = '1' if line.base == old.base else '1, 2'
            rows.append(row(old, 'T', reasons))
            if line:
                rows.append(row(line, 'U'))
        return rows + [row(line, 'U') for line in new.values()]

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the statement first."))
        filename = self._om_xlsx_filename()
        self.with_context(**{self._om_compute_key: True}).write({
            'xlsx_file': BinaryBytes(self._hu_build_xlsx(), filename), 'xlsx_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }

    def _hu_build_xlsx(self):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        header = workbook.add_format({'bold': True, 'bg_color': '#EDE7F1', 'border': 1, 'text_wrap': True})
        number = workbook.add_format({'num_format': '#,##0'})
        total = workbook.add_format({'num_format': '#,##0', 'bold': True})
        date = workbook.add_format({'num_format': 'yyyy-mm-dd'})
        rows = self._hu_rows()
        for sheet_code, label in self._hu_sheets():
            # no "[]:*?/\\" in the name of a worksheet
            sheet = workbook.add_worksheet('A60-%s' % sheet_code)
            sheet.set_column(0, 0, 10)
            sheet.set_column(1, 6, 20)
            sheet.write(0, 0, '%s - %s' % (self.name, label), workbook.add_format({'bold': True, 'font_size': 13}))
            sheet.write_row(2, 0, [self.env._("Country Code (a)"), self.env._("EU VAT Number (b)"),
                                   self.env._("Amount (c), thousand HUF"),
                                   self.env._("Mark"), self.env._("T/U"), self.env._("Reason of the Correction"),
                                   self.env._("Partner")], header)
            index = 2
            for index, row in enumerate([row for row in rows if row['sheet'] == sheet_code], start=3):
                sheet.write_string(index, 0, row['code'])
                sheet.write_string(index, 1, row['number'])
                sheet.write_number(index, 2, row['base'], number)
                for column, key in enumerate(('mark', 'change', 'reasons', 'name'), start=3):
                    sheet.write_string(index, column, row[key])
            sheet.write(index + 1, 1, self.env._("Total"), header)
            sheet.write_number(index + 1, 2, sum(row['base'] for row in rows if row['sheet'] == sheet_code
                                                 and row['change'] != 'T'), total)
        sheet = workbook.add_worksheet(self.env._("Transactions")[:31])
        sheet.set_column(0, 8, 18)
        sheet.write_row(0, 0, [self.env._("Sheet"), self.env._("Mark"), self.env._("EU VAT Number (b)"),
                               self.env._("Date"), self.env._("Entry"), self.env._("Reference"),
                               self.env._("Partner"), self.env._("Account"), self.env._("Value (HUF)")], header)
        items = sorted(self._hu_items(), key=lambda found: (found[0], found[1].date, found[1].id))
        for index, (key, item, value) in enumerate(items, start=1):
            move = item.move_id
            sheet.write_row(index, 0, [key[0], key[1], key[2] + key[3]])
            sheet.write_datetime(index, 3, fields.Datetime.to_datetime(item.date), date)
            for column, text in enumerate((move.name, move.ref, move.commercial_partner_id.name,
                                           item.account_id.code), start=4):
                sheet.write_string(index, column, text or '')
            sheet.write_number(index, 8, value, number)
        workbook.close()
        return output.getvalue()

    @api.model
    def _hu_sheets(self):
        return self.env['om.l10n.hu.a60.line']._fields['sheet']._description_selection(self.env)

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_hu_a60.action_report_a60').report_action(self)


class OmL10nHuA60Line(models.Model):
    _name = 'om.l10n.hu.a60.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Hungarian Recapitulative Statement Line'

    return_id = fields.Many2one('om.l10n.hu.a60', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    partner_id = fields.Many2one('res.partner', readonly=True, ondelete='restrict')
    sheet = fields.Selection(SHEETS, required=True, readonly=True)
    mark = fields.Selection(
        [('B', 'B - Triangular, as the intermediary'), ('C', 'C - Triangular, as the final customer'),
         ('K', 'K - Indirect customs representative'), ('R', 'R - Tax warehouse keeper'),
         ('V', 'V - Transfer of own goods')], readonly=True)
    country_code = fields.Char(readonly=True)
    vat_number = fields.Char(string='EU VAT Number', readonly=True,
                             help="Without the country code; 0 when the number of the supplier is not known.")
    box = fields.Char(string='Sheet Number')
    base = fields.Float(string='Amount (thousand HUF)', digits=(16, 0))
    computed_base = fields.Float(string='Amount (Computed)', digits=(16, 0), readonly=True)
    books_base = fields.Float(string='Amount (Books)', digits=(16, 0), readonly=True)
    difference = fields.Float(compute='_compute_difference', digits=(16, 0))
    adjustment_ids = fields.One2many('om.l10n.hu.a60.adjustment', 'line_id', string='Adjustments')

    def _hu_line_key(self):
        self.ensure_one()
        known = self.vat_number
        return (self.sheet, self.mark or '', self.country_code or '', known or '',
                0 if known else self.partner_id.id)

    @api.depends('books_base')
    def _compute_can_drill(self):
        for line in self:
            line.can_drill = bool(line.books_base)

    def action_open_items(self):
        self.ensure_one()
        key = self._hu_line_key()
        items = self.env['account.move.line'].union(
            [item for other, item, _value in self.return_id._hu_items() if other == key])
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', items.ids)],
            'context': {'create': False},
        }


class OmL10nHuA60Adjustment(models.Model):
    _name = 'om.l10n.hu.a60.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Hungarian Recapitulative Statement Adjustment'

    return_id = fields.Many2one('om.l10n.hu.a60', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.hu.a60.line', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id)]")
    base = fields.Float(string='Amount (thousand HUF)', digits=(16, 0), help="Added to the line; negative to reduce "
                                                                             "it.")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nHuA60Check(models.Model):
    _name = 'om.l10n.hu.a60.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Hungarian Recapitulative Statement Check'

    return_id = fields.Many2one('om.l10n.hu.a60', string='Statement', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Statement Status')
