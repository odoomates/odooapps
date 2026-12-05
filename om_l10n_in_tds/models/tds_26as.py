import csv
import io
import re
from datetime import date, datetime

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

TAN_RE = re.compile(r'^[A-Z]{4}[0-9]{5}[A-Z]$')
SECTION_RE = re.compile(r'^(19[2-6][A-Z0-9()]*|206C[A-Z0-9()]*|39[2-4]\(.*|10[0-9]{2})$', re.IGNORECASE)
DATE_FORMATS = ('%d-%b-%Y', '%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%d.%m.%Y', '%d-%b-%y')
MATCH_TOLERANCE = 1.0


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or '').strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(value):
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or '').replace(',', '').strip()
    try:
        return float(text)
    except ValueError:
        return None


def parse_26as_text(text):
    """ Part I (tax deducted at source) of the Form 26AS text file downloaded from TRACES ('^' delimited).

    Deductor rows carry the deductor name and TAN; the transaction rows below them carry the section, the
    transaction date, the booking status and the amounts paid, deducted and deposited.
    """
    entries = []
    current = None
    in_part = None
    for raw in text.splitlines():
        fields_ = [f.strip() for f in raw.split('^')]
        joined = ' '.join(fields_).upper()
        if joined.startswith('PART') or 'PART-' in joined[:12] or 'PART ' in joined[:12]:
            in_part = 'I' if re.search(r'PART[\s-]*I\b', joined) and not re.search(r'PART[\s-]*I[IV]', joined) \
                else 'other'
            continue
        if in_part == 'other':
            continue
        tan_index = next((i for i, f in enumerate(fields_) if TAN_RE.match(f)), None)
        if tan_index is not None:
            current = {'tan': fields_[tan_index], 'name': fields_[tan_index - 1] if tan_index else ''}
            continue
        if not current:
            continue
        day = next((parse_date(f) for f in fields_ if parse_date(f)), None)
        section = next((f for f in fields_ if SECTION_RE.match(f)), '')
        amounts = [parse_amount(f) for f in fields_ if re.match(r'^-?[0-9,]+\.[0-9]{2}$', f)]
        if day and len(amounts) >= 2:
            status = next((f for f in fields_ if f in ('F', 'U', 'P', 'O', 'M', 'Z')), '')
            entries.append({
                'tan': current['tan'], 'deductor_name': current['name'], 'section': section, 'date': day,
                'booking_status': status, 'amount_paid': amounts[-3] if len(amounts) >= 3 else 0.0,
                'tax_amount': amounts[-2] if len(amounts) >= 3 else amounts[-2],
                'deposited_amount': amounts[-1],
            })
    return entries


HEADERS = {
    'tan': ('tan', 'tan of deductor', 'tan of deductor/collector', 'tan of deductor / collector'),
    'deductor_name': ('name of deductor', 'deductor name', 'name', 'name of deductor/collector', 'deductor'),
    'section': ('section', 'section code', 'information code'),
    'date': ('transaction date', 'date', 'date of payment/credit', 'date of transaction'),
    'amount_paid': ('amount paid / credited', 'amount paid/credited', 'amount paid', 'amount', 'gross amount'),
    'tax_amount': ('tax deducted', 'tds deducted', 'tax deducted / collected', 'tds', 'tax deducted/collected'),
    'deposited_amount': ('tds deposited', 'tax deposited', 'tds deposited / tcs deposited'),
}


def parse_table(rows):
    """ Rows of a spreadsheet or CSV (26AS or AIS export) with a header row naming the TAN and the tax. """
    header_index = mapping = None
    for index, row in enumerate(rows):
        cells = [str(c or '').strip().lower() for c in row]
        found = {}
        for key, names in HEADERS.items():
            for col, text in enumerate(cells):
                if text in names and key not in found:
                    found[key] = col
        if 'tan' in found and 'tax_amount' in found:
            header_index, mapping = index, found
            break
    if mapping is None:
        return []
    entries = []

    def cell(row, key):
        col = mapping.get(key)
        return row[col] if col is not None and col < len(row) else None

    for row in rows[header_index + 1:]:
        tan = str(cell(row, 'tan') or '').strip().upper()
        tax = parse_amount(cell(row, 'tax_amount'))
        if not TAN_RE.match(tan) or tax is None:
            continue
        entries.append({
            'tan': tan, 'deductor_name': str(cell(row, 'deductor_name') or '').strip(),
            'section': str(cell(row, 'section') or '').strip(), 'date': parse_date(cell(row, 'date')),
            'booking_status': '',
            'amount_paid': parse_amount(cell(row, 'amount_paid')) or 0.0, 'tax_amount': tax,
            'deposited_amount': parse_amount(cell(row, 'deposited_amount')) or tax,
        })
    return entries


class OmL10nInTds26as(models.Model):
    _name = 'om.l10n.in.tds.26as'
    _description = 'TDS Receivable Reconciliation (26AS / AIS)'
    _inherit = ['mail.thread']
    _order = 'year_start desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year_start = fields.Integer(string='Financial Year', required=True,
                                default=lambda self: self.env['om.l10n.in.tds.return']._default_year_start())
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    file_data = fields.Binary(string='26AS / AIS File', attachment=True)
    file_name = fields.Char()
    entry_ids = fields.One2many('om.l10n.in.tds.26as.entry', 'statement_id', string='Statement Entries')
    match_ids = fields.One2many('om.l10n.in.tds.26as.match', 'statement_id', string='Reconciliation')
    statement_total = fields.Monetary(compute='_compute_totals', string='Tax in 26AS / AIS')
    books_total = fields.Monetary(compute='_compute_totals', string='Tax in the Books')
    difference_count = fields.Integer(compute='_compute_totals')

    @api.depends('year_start')
    def _compute_name(self):
        for statement in self:
            statement.name = '26AS / AIS %s-%02d' % (statement.year_start, (statement.year_start + 1) % 100)

    @api.depends('year_start')
    def _compute_dates(self):
        for statement in self:
            statement.date_from = date(statement.year_start, 4, 1)
            statement.date_to = date(statement.year_start + 1, 3, 31)

    @api.depends('match_ids.statement_amount', 'match_ids.books_amount', 'match_ids.status')
    def _compute_totals(self):
        for statement in self:
            statement.statement_total = sum(statement.match_ids.mapped('statement_amount'))
            statement.books_total = sum(statement.match_ids.mapped('books_amount'))
            statement.difference_count = len(statement.match_ids.filtered(lambda m: m.status != 'matched'))

    def action_import(self):
        self.ensure_one()
        if not self.file_data:
            raise UserError(self.env._("Choose the 26AS text file or a 26AS / AIS spreadsheet first."))
        content = self.file_data.content if hasattr(self.file_data, 'content') else self.file_data
        if isinstance(content, str):
            content = content.encode()
        entries = self._parse(content, (self.file_name or '').lower())
        if not entries:
            raise UserError(self.env._("No tax deducted at source was found in this file."))
        self.entry_ids = [Command.clear()] + [Command.create(entry) for entry in entries]
        return self.action_reconcile()

    @api.model
    def _parse(self, content, file_name):
        if file_name.endswith(('.xlsx', '.xls')):
            return parse_table(self._read_spreadsheet(content, file_name))
        text = content.decode('utf-8-sig', errors='ignore')
        if '^' in text:
            return parse_26as_text(text)
        return parse_table(list(csv.reader(io.StringIO(text))))

    @api.model
    def _read_spreadsheet(self, content, file_name):
        if file_name.endswith('.xlsx'):
            import openpyxl  # noqa: PLC0415
            workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            return [list(row) for sheet in workbook.worksheets for row in sheet.iter_rows(values_only=True)]
        import xlrd  # noqa: PLC0415
        book = xlrd.open_workbook(file_contents=content)
        rows = []
        for sheet in book.sheets():
            for index in range(sheet.nrows):
                row = []
                for col in range(sheet.ncols):
                    cell = sheet.cell(index, col)
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        row.append(xlrd.xldate.xldate_as_datetime(cell.value, book.datemode))
                    else:
                        row.append(cell.value)
                rows.append(row)
        return rows

    def _books_lines(self):
        """ TDS deducted by customers: sale withholding taxes (TDS receivable) of the year. """
        self.ensure_one()
        return self.env['account.move.line'].search([
            ('company_id', 'child_of', self.company_id.root_id.id),
            ('parent_state', '=', 'posted'),
            ('tax_line_id.om_tds_section_id.kind', '=', 'tds'),
            ('tax_line_id.type_tax_use', '=', 'sale'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ])

    def action_reconcile(self):
        """ Compare, per customer (TAN), the tax deducted in the books with the 26AS / AIS. """
        for statement in self:
            rounding = statement.currency_id.rounding
            books = {}
            for line in statement._books_lines():
                partner = line.partner_id.commercial_partner_id
                key = (partner.l10n_in_tan or '').strip().upper() or 'partner-%s' % partner.id
                data = books.setdefault(key, {'partner': partner, 'amount': 0.0, 'lines': line.browse()})
                data['amount'] += line.balance
                data['lines'] |= line
            in_statement = {}
            for entry in statement.entry_ids:
                if entry.date and not (statement.date_from <= entry.date <= statement.date_to):
                    continue
                data = in_statement.setdefault(entry.tan, {'name': entry.deductor_name, 'amount': 0.0})
                data['amount'] += entry.tax_amount
            partners = self.env['res.partner'].search([('l10n_in_tan', 'in', list(in_statement))])
            by_tan = {p.l10n_in_tan.strip().upper(): p.commercial_partner_id for p in partners}
            matches = []
            for key in sorted(set(books) | set(in_statement)):
                book = books.get(key)
                found = in_statement.get(key)
                book_amount = book['amount'] if book else 0.0
                statement_amount = found['amount'] if found else 0.0
                if not found:
                    status = 'missing_statement'
                elif not book:
                    status = 'missing_books'
                elif float_compare(abs(book_amount - statement_amount), MATCH_TOLERANCE,
                                   precision_rounding=rounding) <= 0:
                    status = 'matched'
                else:
                    status = 'difference'
                partner = book['partner'] if book else by_tan.get(key)
                matches.append({
                    'tan': key if not key.startswith('partner-') else False,
                    'partner_id': partner.id if partner else False,
                    'deductor_name': found['name'] if found else (partner.name if partner else ''),
                    'books_amount': book_amount, 'statement_amount': statement_amount, 'status': status,
                    'move_line_ids': [Command.set(book['lines'].ids)] if book else [],
                })
            statement.match_ids = [Command.clear()] + [Command.create(values) for values in matches]
        return True


class OmL10nInTds26asEntry(models.Model):
    _name = 'om.l10n.in.tds.26as.entry'
    _description = '26AS / AIS Entry'
    _order = 'tan, date, id'

    statement_id = fields.Many2one('om.l10n.in.tds.26as', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='statement_id.currency_id')
    tan = fields.Char(string='TAN', required=True)
    deductor_name = fields.Char(string='Deductor')
    section = fields.Char()
    date = fields.Date(string='Transaction Date')
    booking_status = fields.Char(string='Status of Booking')
    amount_paid = fields.Monetary(string='Amount Paid / Credited')
    tax_amount = fields.Monetary(string='Tax Deducted')
    deposited_amount = fields.Monetary(string='Tax Deposited')


class OmL10nInTds26asMatch(models.Model):
    _name = 'om.l10n.in.tds.26as.match'
    _description = '26AS / AIS Reconciliation Row'
    _order = 'status desc, tan'

    statement_id = fields.Many2one('om.l10n.in.tds.26as', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='statement_id.currency_id')
    tan = fields.Char(string='TAN')
    partner_id = fields.Many2one('res.partner', string='Customer')
    deductor_name = fields.Char(string='Deductor')
    books_amount = fields.Monetary(string='In the Books')
    statement_amount = fields.Monetary(string='In 26AS / AIS')
    difference = fields.Monetary(compute='_compute_difference', store=True)
    status = fields.Selection([
        ('matched', 'Matched'),
        ('difference', 'Difference'),
        ('missing_statement', 'Missing in 26AS / AIS'),
        ('missing_books', 'Missing in the books'),
    ], required=True)
    move_line_ids = fields.Many2many('account.move.line', string='Journal Items')

    @api.depends('books_amount', 'statement_amount')
    def _compute_difference(self):
        for match in self:
            match.difference = match.statement_amount - match.books_amount
