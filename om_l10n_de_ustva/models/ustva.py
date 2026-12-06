"""The German VAT advance return (Umsatzsteuer-Voranmeldung) on the tax return frame of om_account_tax_return: the
Kennzahlen of the German tax report of l10n_de, bases in whole euros, the due date with the permanent extension,
the special advance payment deducted in December, the header fields of the form and a print for manual entry."""
import math

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round

from .ustva_rows import (ADVANCE_CODE, KZ60_CODE, KZ60_LABEL, LABELS, RESULT_CODE, ROWS, SECTIONS,
                         SPECIAL_PREPAYMENT_CODE, TAX_REPORT, TOTAL_ROWS)

GERMAN_CHARTS = ('de_skr03', 'de_skr04')


def whole_euros(amount):
    """A base of the form: whole euros, the cents dropped (rounded to the cent first, so that 99.999999 is 99)."""
    return float(math.trunc(float_round(amount or 0.0, precision_digits=2)))


class OmL10nDeUstva(models.Model):
    """A German VAT advance return for a month or a quarter, on the tax return frame: the figures of the form USt 1
    A, read from the German tax report of the localization, to type in by hand. Nothing is sent from Odoo: the
    return is marked as filed with the transfer ticket of Mein ELSTER, then the Tax Closing locks the period."""
    _name = 'om.l10n.de.ustva'
    _inherit = ['om.tax.return.mixin']
    _description = 'German VAT Advance Return (UStVA)'

    _om_line_model = 'om.l10n.de.ustva.line'
    _om_adjustment_model = 'om.l10n.de.ustva.adjustment'
    _om_check_model = 'om.l10n.de.ustva.check'

    vat = fields.Char(string='VAT ID (USt-IdNr.)')
    tax_number = fields.Char(string='Tax Number (Steuernummer)', related='company_id.l10n_de_stnr')
    reference = fields.Char(string='Transfer Ticket', help="The transfer ticket Mein ELSTER gives for the return sent.")
    date_due = fields.Date(help="The 10th day after the period (one month later with the permanent extension), moved "
                                "to the next working day after a Saturday or a Sunday (§ 108 (3) AO). Public holidays "
                                "are not taken into account.")
    extension = fields.Boolean(
        string='Permanent Extension (Dauerfristverlängerung)',
        default=lambda self: self.env.company.om_de_ustva_extension,
        help="The deadline of the return is one month later (§§ 46 to 48 UStDV).")
    # header fields of the form
    is_correction = fields.Boolean(string='Corrected Return (Kz 10)', tracking=True,
                                   help="A return correcting a return already sent for the same period.")
    documents_attached = fields.Boolean(string='Documents Attached (Kz 22)')
    change_date = fields.Date(string='Change from the Small Business Scheme (Kz 70)',
                              help="Date of the supply with which the turnover limit of § 19 UStG was exceeded.")
    offset_requested = fields.Boolean(string='Offset Requested / Refund Assigned (Kz 29)')
    no_direct_debit = fields.Boolean(string='No SEPA Direct Debit This Time (Kz 26)')
    additional_info = fields.Selection(
        [('1', '1 - Facts relevant for tax could not be declared'),
         ('2', '2 - A legal view differing from the tax authorities is taken'),
         ('3', '3 - Facts are to be examined in more depth'),
         ('4', '4 - Several of these reasons')],
        string='Additional Information (Kz 500)')
    line_ids = fields.One2many('om.l10n.de.ustva.line', 'return_id', string='Kennzahlen')
    adjustment_ids = fields.One2many('om.l10n.de.ustva.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.de.ustva.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    advance = fields.Monetary(string='Advance Payment or Surplus (Row 48)', compute='_compute_totals', store=True)
    special_prepayment = fields.Monetary(
        string='Special Advance Payment Deducted (Kz 39)', compute='_compute_totals', store=True,
        help="The special advance payment of the permanent extension, deducted in the last return of the year: the "
             "journal items tagged with Kz 39, else the special advance payment registered for the year.")
    amount_due = fields.Monetary(
        string='Remaining Advance Payment (Kz 83)', compute='_compute_totals', store=True,
        help="Positive: to pay to the tax office; negative: the surplus refunded.")

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('line_ids.tax', 'line_ids.report_line_id')
    def _compute_totals(self):
        for record in self:
            taxes = {line.report_line_id.code: line.tax for line in record.line_ids if line.report_line_id}
            record.advance = taxes.get(ADVANCE_CODE, 0.0)
            record.special_prepayment = taxes.get(SPECIAL_PREPAYMENT_CODE, 0.0)
            record.amount_due = taxes.get(RESULT_CODE, 0.0)

    # ------------------------------------------------------------------
    # The frame: periods, name, due date
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("UStVA")

    @api.depends('date_from', 'date_to', 'period_type', 'is_correction')
    def _compute_name(self):
        for record in self:
            if not record.date_from:
                record.name = record._om_return_label()
                continue
            if record.period_type == 'quarterly':
                name = self.env._("UStVA %(year)s Q%(quarter)s", year=record.date_from.year,
                                  quarter=(record.date_from.month - 1) // 3 + 1)
            else:
                name = self.env._("UStVA %(year)s-%(month)02d", year=record.date_from.year,
                                  month=record.date_from.month)
            record.name = self.env._("%(name)s (corrected)", name=name) if record.is_correction else name

    @api.model
    def _om_first_month(self, company):
        # calendar quarters (§ 18 (2) UStG)
        return 1

    def _om_due_date(self, date_to):
        """The 10th day after the period, one month later with the permanent extension, moved to the next working
        day after a weekend."""
        due = (date_to + relativedelta(days=1)).replace(day=10)
        if len(self) == 1 and self.extension:
            due += relativedelta(months=1)
        while due.weekday() >= 5:
            due += relativedelta(days=1)
        return due

    @api.depends('date_from', 'period_type', 'extension')
    def _compute_dates(self):
        super()._compute_dates()

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        super()._check_period()
        for record in self:
            if record.period_type == 'yearly':
                raise ValidationError(self.env._(
                    "A VAT advance return is monthly or quarterly; the annual return is filed on its own form."))

    def _om_overlap_domain(self):
        # a corrected return (Kz 10) replaces the return of the same period
        if self.is_correction:
            return [('id', '=', False)]
        return [('is_correction', '=', False)]

    # ------------------------------------------------------------------
    # The frame: figures of the German tax report
    # ------------------------------------------------------------------

    @api.model
    def _om_default_report(self, company):
        return self.env.ref(TAX_REPORT, raise_if_not_found=False) or self.env['account.report']

    @api.model
    def _om_box(self, report_line):
        """The Kennzahlen of a line ("81", "35/36"); the totals and headings have none."""
        name = (report_line.name or '').strip()
        number = name.split('.', 1)[0] if '.' in name else ''
        return number if number[:1].isdigit() else ''

    @api.model
    def _om_column_of(self, expression):
        if expression.report_line_id.code == KZ60_CODE:
            return 'base' if expression.label == KZ60_LABEL else None
        return super()._om_column_of(expression)

    def _om_books(self):
        """The figures of the books, as the form takes them: the bases in whole euros, Kz 39 from the special
        advance payment registered for the year when no journal item carries it."""
        books = super()._om_books()
        for report_line, values in books.items():
            if 'base' in values:
                values['base'] = whole_euros(values['base'])
            if report_line.code == SPECIAL_PREPAYMENT_CODE and 'tax' in values \
                    and self.currency_id.is_zero(values['tax']):
                prepayment = self._de_registered_prepayment()
                if prepayment:
                    values['tax'] = prepayment.amount
        return books

    def _de_needs_prepayment(self):
        """The last return of the year of a monthly filer with the permanent extension deducts the special advance
        payment."""
        self.ensure_one()
        return bool(self.extension and self.period_type == 'monthly' and self.date_to and self.date_to.month == 12)

    def _de_registered_prepayment(self):
        self.ensure_one()
        if not self._de_needs_prepayment():
            return self.env['om.l10n.de.ustva.svz']
        return self.env['om.l10n.de.ustva.svz'].search([
            ('company_id', '=', self.company_id.id), ('year', '=', self.date_to.year)], limit=1)

    def _om_result_line(self):
        self.ensure_one()
        return self.line_ids.filtered(lambda line: line.report_line_id.code == RESULT_CODE)[:1] \
            or super()._om_result_line()

    def _om_xlsx_filename(self):
        self.ensure_one()
        number = ''.join(char for char in (self.tax_number or self.company_id.vat or '') if char.isalnum())
        return 'UStVA_%s_%s.xlsx' % (number or self.company_id.id, self.date_to.strftime('%Y%m'))

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_check_values(self):
        checks = super()._om_check_values()
        company = self.company_id
        _ = self.env._

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        # the return is filed under the tax number (Steuernummer); the VAT ID is not asked on the form
        if company.l10n_de_stnr:
            checks = [check for check in checks if check['code'] != 'company_vat']
        else:
            add('error', 'tax_number', _("The tax number (Steuernummer) of %(company)s is missing: it identifies the "
                                         "return in Mein ELSTER.", company=company.name), partner=company.partner_id)
        if self.is_correction:
            # a corrected return takes the documents entered after the first return of its period was filed
            in_period = set(self.env['account.move'].search(self._om_period_domain()).ids)
            checks = [check for check in checks
                      if not (check['code'] == 'after_filing' and check['move_id'] in in_period)]
        # a purchase tax reaches its box through its tax line only (Kz 66, 61, 62...): no grid on the base line
        reaching = self._de_taxes_with_grids()
        checks = [check for check in checks if not (check['code'] == 'no_box' and check['move_id']
                                                   and not self._de_unreached_taxes(check['move_id'], reaching))]
        if (company.root_id.chart_template or '') not in GERMAN_CHARTS:
            add('error', 'german_chart', _("%(company)s does not keep its books on a German chart of accounts (SKR03, "
                                           "SKR04): the Kennzahlen come from its tax grids.", company=company.name))
        for line in self.line_ids.filtered(lambda line: line.has_base and line.base != int(line.base)):
            add('error', 'whole_euros', _("Kz %(box)s: the bases of the form are in whole euros.",
                                          box=line.box or line.name))
        if self._de_needs_prepayment():
            if not self._de_registered_prepayment() and self.currency_id.is_zero(self.special_prepayment):
                add('warning', 'special_prepayment', _(
                    "No special advance payment is registered for %(year)s: Kz 39 is zero in this December return.",
                    year=self.date_to.year))
        elif self.extension and self.period_type == 'quarterly':
            add('info', 'quarterly_extension', _(
                "Quarterly filers with the permanent extension pay no special advance payment (§ 47 (1) UStDV)."))
        return checks

    def _de_taxes_with_grids(self):
        """The taxes whose repartition lines carry a grid of the German tax report."""
        self.ensure_one()
        tags = self._om_report_tags()
        return self.env['account.tax.repartition.line'].sudo().search([('tag_ids', 'in', tags.ids)]).tax_id

    def _de_unreached_taxes(self, move_id, reaching):
        """The taxes of the product lines of a posted document that reach no grid, neither on the base line nor
        through their repartition lines."""
        tags = self._om_report_tags()
        lines = self.env['account.move'].browse(move_id).invoice_line_ids.filtered(
            lambda line: line.tax_ids and not (line.tax_tag_ids & tags))
        return lines.tax_ids - reaching

    # ------------------------------------------------------------------
    # The form: rows and Kennzahlen for manual entry
    # ------------------------------------------------------------------

    def _de_form_sections(self):
        """[(section label, [rows])] in the order of the form USt 1 A, each row a dict {row, kz_base, kz_tax, name,
        base, tax, total}; the rows without figure in the return are left out."""
        self.ensure_one()
        lines = {line.report_line_id.code: line for line in self.line_ids if line.report_line_id}
        result = []
        current = None
        for row, section, kz_base, kz_tax, code in ROWS:
            line = lines.get(code)
            if not line:
                continue
            if section != current:
                result.append((str(SECTIONS[section]), []))
                current = section
            result[-1][1].append({
                'row': row, 'kz_base': kz_base, 'kz_tax': kz_tax, 'name': str(LABELS[row]),
                'base': line.base if line.has_base else None, 'tax': line.tax if line.has_tax else None,
                'total': row in TOTAL_ROWS,
            })
        return result

    def _de_kennzahlen(self):
        """[(Kz, label, value)] to type in by hand: the header fields set and the Kennzahlen with a figure."""
        self.ensure_one()
        _ = self.env._
        entries = []
        if self.is_correction:
            entries.append(('10', _("Corrected return"), '1'))
        if self.documents_attached:
            entries.append(('22', _("Documents attached"), '1'))
        if self.change_date:
            entries.append(('70', _("Change from the small business scheme"),
                            self.change_date.strftime('%d.%m.%Y')))
        currency = self.currency_id
        for _label, rows in self._de_form_sections():
            for row in rows:
                for kz, value, cents in ((row['kz_base'], row['base'], False), (row['kz_tax'], row['tax'], True)):
                    if kz and value is not None and not currency.is_zero(value):
                        entries.append((kz, row['name'], self._de_amount(value, cents)))
        if self.offset_requested:
            entries.append(('29', _("Offset requested / refund assigned"), '1'))
        if self.no_direct_debit:
            entries.append(('26', _("No SEPA direct debit for this period"), '1'))
        if self.additional_info:
            entries.append(('500', _("Additional information on the return"), self.additional_info))
        return entries

    @api.model
    def _de_amount(self, value, cents=True):
        """An amount written as on the German form: 1.234,56 (whole euros: 1.234)."""
        text = '{:,.2f}'.format(value) if cents else '{:,.0f}'.format(value)
        return text.replace(',', ' ').replace('.', ',').replace(' ', '.')

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        if self.line_ids:
            data['boxes'].append({'box': '', 'name': _("Kennzahlen for Manual Entry"), 'level': 0, 'section': True,
                                  'manual': False, 'note': '', 'base': None, 'tax': None, 'adjustment': None})
            for kz, name, value in self._de_kennzahlen():
                data['boxes'].append({'box': kz, 'name': name, 'level': 1, 'section': False, 'manual': False,
                                      'note': value, 'base': None, 'tax': None, 'adjustment': None})
        columns = {**data['labels']['columns'], 'base': _("Base (whole EUR)"), 'tax': _("Tax")}
        data['labels'].update(columns=columns, base=columns['base'], tax=columns['tax'], box=_("Kz"),
                              vat=_("VAT ID"), reference=_("Transfer Ticket"), sheet_return=_("UStVA"),
                              note=_("Note / value"))
        data['vat'] = self.tax_number or data['vat']
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_de_ustva.action_report_ustva').report_action(self)


class OmL10nDeUstvaLine(models.Model):
    _name = 'om.l10n.de.ustva.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'German VAT Advance Return Line'

    return_id = fields.Many2one('om.l10n.de.ustva', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    box = fields.Char(string='Kz')
    base = fields.Monetary(string='Base (whole EUR)', help="Whole euros, as the form asks.")
    tax = fields.Monetary(string='Tax')


class OmL10nDeUstvaAdjustment(models.Model):
    _name = 'om.l10n.de.ustva.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'German VAT Advance Return Adjustment'

    return_id = fields.Many2one('om.l10n.de.ustva', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.de.ustva.line', string='Kz', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nDeUstvaCheck(models.Model):
    _name = 'om.l10n.de.ustva.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'German VAT Advance Return Check'

    return_id = fields.Many2one('om.l10n.de.ustva', string='Return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')
