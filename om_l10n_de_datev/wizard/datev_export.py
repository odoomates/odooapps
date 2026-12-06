import io
import zipfile
from collections import defaultdict
from datetime import datetime
from urllib.parse import urlencode

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from ..models import datev_format as fmt

# Tax key that cancels the automatic tax of a DATEV automatic account (Aufhebung der Automatik)
TAX_KEY_NO_AUTOMATIC = '40'


class OmDatevExport(models.TransientModel):
    _name = 'om.l10n.de.datev.export'
    _description = 'DATEV Export'

    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)])
    date_from = fields.Date(string='From', required=True, default=lambda self: self._default_date_from())
    date_to = fields.Date(string='To', required=True, default=lambda self: self._default_date_to())
    content = fields.Selection([
        ('all', 'Bookings, Customers/Vendors and Accounts'),
        ('booking', 'Bookings (Buchungsstapel)'),
        ('partner', 'Customers and Vendors (Debitoren/Kreditoren)'),
        ('account', 'Account Labels (Kontenbeschriftungen)'),
    ], string='Content', required=True, default='all')
    encoding = fields.Selection([
        ('cp1252', 'Windows-1252 (DATEV default)'),
        ('utf-8', 'UTF-8 with byte order mark'),
    ], string='Character Set', required=True, default='cp1252')
    split_by_month = fields.Boolean(
        string='One File per Month', default=True,
        help="DATEV recommends one batch per booking period.")
    allow_open_period = fields.Boolean(
        string='Export an Open Period',
        help="By default only a period up to the lock date of the company can be exported (GoBD). Tick to export an "
             "open period, for a preview or a provisional transfer: such batches are never locked in DATEV.")
    all_accounts = fields.Boolean(
        string='All Accounts',
        help="Export the labels of all accounts of the company, not only of the accounts used in the period.")
    datev_file = fields.Binary(string='File', readonly=True, attachment=False)
    datev_filename = fields.Char(readonly=True)
    check_html = fields.Html(string='Checks', readonly=True, sanitize=False)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft')

    def _default_date_from(self):
        today = fields.Date.context_today(self)
        return (today.replace(day=1) - relativedelta(months=1))

    def _default_date_to(self):
        today = fields.Date.context_today(self)
        return today.replace(day=1) - relativedelta(days=1)

    @api.onchange('company_id', 'date_from', 'date_to', 'content', 'encoding', 'split_by_month',
                  'allow_open_period', 'all_accounts')
    def _onchange_reset_file(self):
        self.datev_file = False
        self.datev_filename = False
        self.check_html = False
        self.state = 'draft'

    # ------------------------------------------------------------------
    # Checks of the settings and the period
    # ------------------------------------------------------------------
    def _om_fiscal_year_start(self):
        company = self.company_id
        start = company.compute_fiscalyear_dates(self.date_from)['date_from']
        end = company.compute_fiscalyear_dates(self.date_from)['date_to']
        if self.date_to > end:
            raise UserError(_("A DATEV batch covers one fiscal year: the period must end by %(end)s.",
                              end=fields.Date.to_string(end)))
        return start

    def _om_lock_date(self):
        company = self.company_id
        dates = [d for d in (company.fiscalyear_lock_date, company.hard_lock_date) if d]
        return max(dates) if dates else None

    def _om_period_locked(self):
        lock = self._om_lock_date()
        return bool(lock and self.date_to <= lock)

    def _om_check_settings(self):
        company = self.company_id
        problems = []
        if not company.om_datev_consultant_number:
            problems.append(_("Set the DATEV consultant number (Beraternummer) in the Accounting settings."))
        if not company.om_datev_client_number:
            problems.append(_("Set the DATEV client number (Mandantennummer) in the Accounting settings."))
        if company.currency_id.name != 'EUR':
            problems.append(_("The company currency is %(currency)s: DATEV clients keep their books in EUR.",
                              currency=company.currency_id.name))
        if problems:
            raise UserError('\n'.join(problems))
        if not self.date_from or not self.date_to or self.date_from > self.date_to:
            raise UserError(_("Select a valid period."))
        self._om_fiscal_year_start()
        if not self._om_period_locked() and not self.allow_open_period:
            lock = self._om_lock_date()
            raise UserError(_(
                "The period is not locked (lock date: %(lock)s). Lock it in the Accounting settings first, or tick "
                "'Export an Open Period' for a provisional export.",
                lock=fields.Date.to_string(lock) if lock else _("none")))

    def _om_header_values(self, date_from=None, date_to=None):
        company = self.company_id
        chart = {'de_skr03': '03', 'de_skr04': '04'}.get(company.chart_template, '')
        return {
            'consultant': company.om_datev_consultant_number,
            'client': company.om_datev_client_number,
            'fy_start': self._om_fiscal_year_start(),
            'account_length': company.om_datev_account_length or 4,
            'date_from': date_from or self.date_from,
            'date_to': date_to or self.date_to,
            'label': 'Odoo %s-%s' % (fields.Date.to_string(date_from or self.date_from),
                                     fields.Date.to_string(date_to or self.date_to)),
            'locked': company.om_datev_lock_batch and self._om_period_locked(),
            'currency': company.currency_id.name,
            'chart': chart,
            'user': self.env.user.login,
            'created': datetime.now(),
        }

    # ------------------------------------------------------------------
    # Account numbers
    # ------------------------------------------------------------------
    def _om_gl_number(self, account, issues):
        """ DATEV number of a general ledger account: digits only, at most the account length; a shorter code is
        filled with zeros on the right; leading zeros are dropped as DATEV writes them. """
        length = self.company_id.om_datev_account_length or 4
        code = (account.with_company(self.company_id).code or '').strip()
        if not code.isdigit() or len(code) > length:
            issues['error'].add(_("Account %(code)s %(name)s: DATEV needs a code of at most %(length)s digits.",
                                  code=code, name=account.name, length=length))
            return None
        number = int(code.ljust(length, '0'))
        if not number:
            issues['error'].add(_("Account %(code)s cannot be exported to DATEV (zero).", code=code))
            return None
        return str(number)

    def _om_partner_kind(self, line):
        account_type = line.account_id.account_type
        if account_type == 'asset_receivable':
            return 'customer'
        if account_type == 'liability_payable':
            return 'vendor'
        return None

    def _om_assign_personal_accounts(self, partners_by_kind):
        """ Give the next free personal account number to the partners that have none, and keep it. """
        company = self.company_id
        Partner = self.env['res.partner'].with_company(company)
        for kind, partners in partners_by_kind.items():
            field = 'om_datev_%s_account' % kind
            low, high = company._om_datev_personal_range(kind)
            missing = partners.with_company(company).filtered(lambda p: not p[field])
            if not missing:
                continue
            used = Partner.with_context(active_test=False).search([(field, '>=', low), (field, '<=', high)])
            next_number = max(used.mapped(field), default=low - 1) + 1
            for partner in missing.sorted('id'):
                if next_number > high:
                    raise UserError(_("No free DATEV personal account left in the range %(low)s-%(high)s.",
                                      low=low, high=high))
                partner.sudo().with_company(company)[field] = next_number
                next_number += 1

    def _om_line_number(self, line, issues):
        if self.company_id.om_datev_personal_accounts:
            kind = self._om_partner_kind(line)
            partner = line.partner_id.commercial_partner_id
            if kind and partner:
                return str(partner.with_company(self.company_id)['om_datev_%s_account' % kind])
            if kind:
                issues['warning'].add(_(
                    "%(move)s: a receivable or payable line without partner is exported on the general ledger account "
                    "%(code)s, which DATEV may refuse when it is a collective account.",
                    move=line.move_id.name, code=line.account_id.code))
        return self._om_gl_number(line.account_id, issues)

    # ------------------------------------------------------------------
    # Bookings
    # ------------------------------------------------------------------
    def _om_moves(self):
        return self.env['account.move'].search([
            ('company_id', 'child_of', self.company_id.id),
            ('state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ], order='date, name, id')

    def _om_coded_tax(self, line):
        """ The tax of a base line when it is the line's only tax and carries a DATEV tax key. """
        taxes = line.tax_ids
        if len(taxes) == 1 and taxes.amount_type != 'group' and taxes.l10n_de_datev_code:
            return taxes
        return self.env['account.tax']

    def _om_pivot(self, lines):
        """ The line the other lines of an entry are booked against: the receivable/payable line, else the bank
        or cash line, else the largest line. """
        def largest(candidates):
            return max(candidates, key=lambda l: (abs(l.balance), -l.id))
        partner_lines = lines.filtered(lambda l: l.account_id.account_type in ('asset_receivable', 'liability_payable'))
        if partner_lines:
            return largest(partner_lines)
        cash_lines = lines.filtered(lambda l: l.account_id.account_type == 'asset_cash')
        if cash_lines:
            return largest(cash_lines)
        return largest(lines)

    def _om_open_item_key(self, move, pivot):
        """ Belegfeld 1: the invoice number; for a payment or bank line matched with one invoice, that invoice's
        number, so DATEV can match the open item. """
        if move.is_invoice(include_receipts=True):
            return move.name
        if pivot.account_id.account_type in ('asset_receivable', 'liability_payable'):
            partials = pivot.matched_debit_ids.debit_move_id | pivot.matched_credit_ids.credit_move_id
            invoices = partials.move_id.filtered(lambda m: m.is_invoice(include_receipts=True))
            if len(invoices) == 1:
                return invoices.name
        return move.name

    def _om_eu_vat(self, move):
        partner = move.commercial_partner_id
        vat = (partner.vat or '').replace(' ', '').upper()
        eu = self.env.ref('base.europe').country_ids.mapped('code') + ['EL', 'XI']
        if move.is_sale_document(include_receipts=True) and len(vat) > 2 and vat[:2] in eu and vat[:2] != 'DE':
            return vat[:15]
        return ''

    def _om_move_rows(self, move, issues):
        """ DATEV rows of an entry: every line against the pivot line. Lines with a tax that has a DATEV tax key
        are exported gross with the key and the tax lines they carry are left out (DATEV books the tax). """
        currency = self.company_id.currency_id
        lines = move.line_ids.filtered(
            lambda l: not currency.is_zero(l.balance) and l.account_id.account_type != 'off_balance')
        if len(lines) < 2:
            return []
        pivot = self._om_pivot(lines)
        pivot_number = self._om_line_number(pivot, issues)
        if not pivot_number:
            return []
        numbers = {line.id: self._om_line_number(line, issues) for line in lines - pivot}
        others = (lines - pivot).filtered(lambda l: numbers[l.id] and numbers[l.id] != pivot_number)
        auto_accounts = self.company_id.om_datev_auto_account_ids

        # Gross lines: taxes with a key whose base lines carry only that tax
        allocated = defaultdict(float)
        gross_tax = {}
        tax_lines = others.filtered('tax_line_id')
        for tax in others.tax_ids:
            if not tax.l10n_de_datev_code:
                continue
            bases = others.filtered(lambda l, t=tax: t in l.tax_ids and not l.tax_line_id)
            if not bases or any(self._om_coded_tax(l) != tax for l in bases):
                continue
            its_tax_lines = tax_lines.filtered(lambda l, t=tax: l.tax_line_id == t)
            # The tax lines must all be booked against the pivot to be left out
            if (lines.filtered(lambda l, t=tax: l.tax_line_id == t) - its_tax_lines):
                continue
            total_base = sum(bases.mapped('balance'))
            total_tax = sum(its_tax_lines.mapped('balance'))
            if currency.is_zero(total_base):
                continue
            rest = total_tax
            ordered = bases.sorted(lambda l: (abs(l.balance), l.id))
            for index, base in enumerate(ordered):
                if index == len(ordered) - 1:
                    share = currency.round(rest)
                else:
                    share = currency.round(total_tax * base.balance / total_base)
                    rest -= share
                allocated[base.id] = share
                gross_tax[base.id] = tax
            for tax_line in its_tax_lines:
                gross_tax[tax_line.id] = False  # left out

        open_item = fmt.belegfeld(self._om_open_item_key(move, pivot))
        if open_item != (self._om_open_item_key(move, pivot) or '')[:36]:
            issues['warning'].add(_(
                "%(move)s: characters DATEV does not allow in Belegfeld 1 (only letters, digits and $ & %% * + - /) "
                "were replaced by '-'.", move=move.name))
        due = move.is_invoice(include_receipts=True) and pivot.date_maturity
        eu_vat = self._om_eu_vat(move)
        locked = '1' if (self.company_id.om_datev_lock_batch and self._om_period_locked()) else '0'
        rows = []
        for line in others.sorted(lambda l: l.id):
            if gross_tax.get(line.id) is False:
                continue
            value = line.balance + allocated.get(line.id, 0.0)
            if currency.is_zero(value):
                continue
            tax = gross_tax.get(line.id)
            key = tax.l10n_de_datev_code if tax else ''
            if line.account_id in auto_accounts:
                # DATEV computes the tax of an automatic account itself
                key = '' if tax else TAX_KEY_NO_AUTOMATIC
            text = line.name or move.ref or move.commercial_partner_id.name or move.name
            rows.append({
                1: fmt.amount(value),
                # The line is the contra account (Gegenkonto): the pivot account (Konto) gets the other side
                2: 'H' if value > 0 else 'S',
                7: pivot_number,
                8: numbers[line.id],
                9: key,
                10: fmt.ddmm(move.date),
                11: open_item,
                14: text,
                40: eu_vat,
                114: locked,
                117: fmt.ddmmyyyy(due) if due else '',
                '_date': move.date,
            })
        return rows

    def _om_partner_lines(self, moves):
        lines = moves.line_ids.filtered(
            lambda l: l.partner_id and l.account_id.account_type in ('asset_receivable', 'liability_payable'))
        partners = defaultdict(lambda: self.env['res.partner'])
        for line in lines:
            partners[self._om_partner_kind(line)] |= line.partner_id.commercial_partner_id
        return partners

    def _om_booking_files(self, moves, issues):
        rows = []
        for move in moves:
            rows.extend(self._om_move_rows(move, issues))
        if not rows:
            issues['warning'].add(_("No posted entry in the period."))
        periods = []
        if self.split_by_month:
            start = self.date_from
            while start <= self.date_to:
                end = min(start + relativedelta(day=31), self.date_to)
                periods.append((start, end))
                start = end + relativedelta(days=1)
        else:
            periods.append((self.date_from, self.date_to))
        files = []
        for start, end in periods:
            period_rows = [r for r in rows if start <= r['_date'] <= end]
            if not period_rows and len(periods) > 1:
                continue
            chunks = [period_rows[i:i + fmt.MAX_BOOKING_ROWS]
                      for i in range(0, len(period_rows), fmt.MAX_BOOKING_ROWS)] or [[]]
            for number, chunk in enumerate(chunks, 1):
                head = fmt.header('booking', self._om_header_values(start, end))
                name = 'EXTF_Buchungsstapel_%s_%s%s.csv' % (
                    start.strftime('%Y%m%d'), end.strftime('%Y%m%d'), '_%s' % number if len(chunks) > 1 else '')
                files.append(('booking', name, fmt.render('booking', head, chunk), len(chunk)))
        return files

    # ------------------------------------------------------------------
    # Master data
    # ------------------------------------------------------------------
    def _om_partner_rows(self, partners_by_kind, issues):
        company = self.company_id
        rows = []
        eu = self.env.ref('base.europe').country_ids.mapped('code') + ['EL', 'XI']
        col = lambda heading: fmt.column_index('partner', heading)  # noqa: E731
        for kind in ('customer', 'vendor'):
            for partner in partners_by_kind.get(kind, self.env['res.partner']).sorted('id'):
                partner = partner.with_company(company)
                number = partner['om_datev_%s_account' % kind]
                vat = (partner.vat or '').replace(' ', '').upper()
                zip_code = (partner.zip or '').replace(' ', '')
                row = {
                    col('Konto'): str(number),
                    col('Adressattyp'): '2' if partner.is_company else '0',
                    col('Kurzbezeichnung'): partner.name,
                    col('Adressart'): 'STR' if partner.street else '',
                    col('Straße'): ' '.join(filter(None, [partner.street, partner.street2])),
                    col('Ort'): partner.city,
                    col('Land'): partner.country_id.code or '',
                    col('Telefon'): partner.phone,
                    col('E-Mail'): partner.email,
                    col('Internet'): partner.website,
                    col('Kunden-/Lief.-Nr.'): partner.ref,
                }
                row[col('Name (Adressattyp Unternehmen)' if partner.is_company
                        else 'Name (Adressattyp keine Angabe)')] = partner.name
                if zip_code.isdigit():
                    row[col('Postleitzahl')] = zip_code
                elif zip_code:
                    issues['warning'].add(_(
                        "%(partner)s: DATEV only takes digits in the postcode; %(zip)s is left out.",
                        partner=partner.display_name, zip=partner.zip))
                if len(vat) > 2 and vat[:2] in eu:
                    row[col('EU-Land')] = vat[:2]
                    row[col('EU-UStID')] = vat[2:]
                for index, bank in enumerate(partner.bank_ids[:5], 1):
                    row[col('Bankbezeichnung %s' % index)] = bank.bank_id.name
                    row[col('IBAN-Nr. %s' % index)] = (bank.acc_number or '').replace(' ', '')
                    row[col('SWIFT-Code %s' % index)] = bank.bank_id.bic
                    row[col('Kennz. Hauptbankverb. %s' % index)] = '1' if index == 1 else '0'
                rows.append(row)
        return rows

    def _om_account_rows(self, moves, issues):
        company = self.company_id
        if self.all_accounts:
            accounts = self.env['account.account'].with_company(company).search(
                [*self.env['account.account']._check_company_domain(company)], order='code')
        else:
            accounts = moves.line_ids.account_id.with_company(company).sorted('code')
        rows = []
        # German labels when German is installed, else the labels of the user's language
        if self.env['res.lang']._lang_get('de_DE'):
            accounts = accounts.with_context(lang='de_DE')
        for account in accounts:
            number = self._om_gl_number(account, issues)
            if not number:
                continue
            rows.append({1: number, 2: account.name, 3: 'de-DE', 4: account.name})
        return rows

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def _om_build(self):
        """ Files of the export: list of (kind, file name, text, rows), and the issues found. """
        self.ensure_one()
        self._om_check_settings()
        self = self.with_company(self.company_id)
        issues = {'error': set(), 'warning': set()}
        moves = self._om_moves()
        unposted = self.env['account.move'].search_count([
            ('company_id', 'child_of', self.company_id.id), ('state', '=', 'draft'),
            ('date', '>=', self.date_from), ('date', '<=', self.date_to)])
        if unposted:
            issues['warning'].add(_("%(count)s draft entries in the period are not exported.", count=unposted))
        files = []
        partners = self._om_partner_lines(moves)
        if self.company_id.om_datev_personal_accounts and self.content in ('all', 'booking', 'partner'):
            self._om_assign_personal_accounts(partners)
        if self.content in ('all', 'booking'):
            files += self._om_booking_files(moves, issues)
        if self.content in ('all', 'partner'):
            if not self.company_id.om_datev_personal_accounts:
                issues['warning'].add(_("Personal accounts are switched off: no customer or vendor is exported."))
            else:
                head = fmt.header('partner', self._om_header_values())
                rows = self._om_partner_rows(partners, issues)
                files.append(('partner', 'EXTF_Debitoren_Kreditoren.csv', fmt.render('partner', head, rows),
                              len(rows)))
        if self.content in ('all', 'account'):
            head = fmt.header('account', self._om_header_values())
            rows = self._om_account_rows(moves, issues)
            files.append(('account', 'EXTF_Kontenbeschriftungen.csv', fmt.render('account', head, rows), len(rows)))
        return files, issues

    def action_export(self):
        self.ensure_one()
        files, issues = self._om_build()
        encoded = []
        replaced = set()
        for kind, name, text, count in files:
            data, chars = fmt.encode(text, self.encoding)
            replaced.update(chars)
            errors, _rows = fmt.check(data, kind)
            for line_number, heading, message in errors[:50]:
                issues['error'].add(_("%(file)s line %(line)s %(column)s: %(message)s",
                                      file=name, line=line_number, column=heading, message=message))
            encoded.append((kind, name, data, count))
        if replaced:
            issues['warning'].add(_(
                "Windows-1252 cannot hold these characters, written in their closest form: %(chars)s. Choose UTF-8 to "
                "keep them.", chars=' '.join(sorted(replaced))))
        summary = [(name, count) for _kind, name, _data, count in encoded]
        values = {'check_html': self._om_check_html(summary, issues), 'state': 'done'}
        if issues['error']:
            values.update(datev_file=False, datev_filename=False)
        elif len(encoded) == 1:
            values.update(datev_file=BinaryBytes(encoded[0][2]), datev_filename=encoded[0][1])
        else:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
                for _kind, name, data, _count in encoded:
                    archive.writestr(name, data)
            values.update(datev_file=BinaryBytes(buffer.getvalue()), datev_filename='DATEV_%s_%s.zip' % (
                self.date_from.strftime('%Y%m%d'), self.date_to.strftime('%Y%m%d')))
        self.write(values)
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def _om_check_html(self, summary, issues):
        parts = [Markup('<table class="table table-sm"><thead><tr><th>%s</th><th class="text-end">%s</th></tr>'
                        '</thead><tbody>') % (_("File"), _("Rows"))]
        for name, count in summary:
            parts.append(Markup('<tr><td>%s</td><td class="text-end">%s</td></tr>') % (name, count))
        parts.append(Markup('</tbody></table>'))
        if issues['error']:
            parts.append(Markup('<div class="alert alert-danger" role="alert"><strong>%s</strong><ul>%s</ul></div>') % (
                _("Errors: no file was created."),
                Markup('').join(Markup('<li>%s</li>') % escape(e) for e in sorted(issues['error']))))
        if issues['warning']:
            parts.append(Markup('<div class="alert alert-warning" role="alert"><ul>%s</ul></div>') % (
                Markup('').join(Markup('<li>%s</li>') % escape(w) for w in sorted(issues['warning']))))
        if not issues['error']:
            parts.append(Markup('<div class="alert alert-success" role="alert">%s</div>') % _(
                "Every file passed the checks of the DATEV format description."))
        return Markup('').join(parts)

    def action_download(self):
        self.ensure_one()
        if not self.datev_file:
            raise UserError(_("Export first."))
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content?' + urlencode({
                'model': self._name, 'id': self.id, 'field': 'datev_file',
                'filename_field': 'datev_filename', 'download': 'true',
            }),
            'target': 'download',
        }
