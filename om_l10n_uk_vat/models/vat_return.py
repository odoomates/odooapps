"""The UK VAT return (VAT100) on the tax return frame of om_account_tax_return: the 9 boxes of the tax report of
l10n_uk, rounded as HMRC takes them, the Flat Rate Scheme, the UK checks and the bridging file for MTD software."""
import csv
import io
import math
import re

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import float_round
from odoo.tools.binary import BinaryBytes

BOXES = ('1', '2', '3', '4', '5', '6', '7', '8', '9')
# boxes 1 to 5 in pounds and pence, boxes 6 to 9 in whole pounds (VAT Notice 700/12, HMRC VAT API)
POUND_BOXES = ('6', '7', '8', '9')
# boxes about goods moved between Northern Ireland and the EU (boxes 2, 8 and 9 since 2021)
NI_BOXES = ('2', '8', '9')
# GB VAT registration number: 9 digits, 12 digits (branch traders), GD/HA + 3 digits (government departments,
# health authorities); with or without the GB/XI prefix
VRN_PATTERN = re.compile(r'^(GB|XI)?(\d{9}|\d{12}|GD\d{3}|HA\d{3})$')
BOX_NAME = re.compile(r'^\s*\[BOX\s*(\d+)\]', re.IGNORECASE)
TERM = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\.([a-z_]+)')
# Flat Rate Scheme: a single purchase of capital goods of this amount or more, VAT included, has its VAT
# reclaimed in box 4 (VAT Notice 733)
FRS_CAPITAL_LIMIT = 2000.0
CAPITAL_ACCOUNT_TYPES = ('asset_fixed', 'asset_non_current')
# errors of earlier returns that may be corrected on the current one: up to 10,000 GBP, or up to 1 % of box 6 with
# a ceiling of 50,000 GBP (VAT Notice 700/45); above, they are reported to HMRC on form VAT652
CORRECTION_LIMIT = 10000.0
CORRECTION_CEILING = 50000.0


def vrn_digits(vat):
    """The VAT registration number without spaces and without the GB/XI prefix."""
    return re.sub(r'^(GB|XI)', '', re.sub(r'\s', '', (vat or '').upper()))


class OmL10nUkVatReturn(models.Model):
    """The UK VAT return of a company and a VAT period, on the tax return frame: the 9 boxes of the tax report of
    the UK localization, rounded as HMRC takes them, the Flat Rate Scheme, the UK checks, the bridging file and the
    filing with the receipt of HMRC."""
    _name = 'om.l10n.uk.vat.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'UK VAT Return'

    _om_line_model = 'om.l10n.uk.vat.return.line'
    _om_adjustment_model = 'om.l10n.uk.vat.adjustment'
    _om_check_model = 'om.l10n.uk.vat.check'

    vat = fields.Char(string='VAT Registration Number')
    date_due = fields.Date(help="One calendar month and seven days after the end of the period (two months for the "
                                "annual accounting scheme): last day to submit and pay.")
    reference = fields.Char(string='HMRC Receipt',
                            help="The receipt of the submission (form bundle number) given by HMRC, directly or "
                                 "through your bridging software.")
    period_key = fields.Char(
        string='Period Key', tracking=True, copy=False,
        help="The key HMRC gives the obligation of this period (for example 26A1), as shown by your MTD software or "
             "your HMRC account.")
    line_ids = fields.One2many('om.l10n.uk.vat.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.l10n.uk.vat.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.uk.vat.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    adjustment_count = fields.Integer(compute='_compute_adjustment_count')
    net_vat = fields.Monetary(
        string='Net VAT', compute='_compute_net_vat', store=True,
        help="Box 5: VAT to pay to HMRC, negative when HMRC owes the company a repayment.")
    repayment = fields.Boolean(string='Repayment', compute='_compute_net_vat', store=True,
                               help="Box 4 is larger than box 3: HMRC owes the company the amount of box 5.")
    flat_rate = fields.Boolean(string='Flat Rate Scheme', readonly=True, copy=False)
    flat_rate_percent = fields.Float(string='Flat Rate (%)', digits=(5, 2), readonly=True, copy=False)
    flat_rate_turnover = fields.Monetary(string='Flat Rate Turnover', readonly=True, copy=False,
                                         help="VAT-inclusive turnover the flat rate applies to.")

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('adjustment_ids')
    def _compute_adjustment_count(self):
        for record in self:
            record.adjustment_count = len(record.adjustment_ids)

    @api.depends('line_ids.base', 'line_ids.box')
    def _compute_net_vat(self):
        for record in self:
            record.net_vat = sum(record.line_ids.filtered(lambda line: line.box == '5').mapped('base'))
            record.repayment = record.net_vat < 0 and not (record.currency_id
                                                           and record.currency_id.is_zero(record.net_vat))

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("VAT Return")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('l10n_uk.tax_report', raise_if_not_found=False) or self.env['account.report']

    def _om_due_date(self, date_to):
        """One calendar month and seven days after the end of the period; two months after the end of the year
        for the annual accounting scheme."""
        if len(self) == 1 and self.period_type == 'yearly':
            return date_to + relativedelta(days=1) + relativedelta(months=2, days=-1)
        return date_to + relativedelta(months=1, days=7)

    @api.model
    def _om_box(self, report_line):
        match = BOX_NAME.match(report_line.name or '')
        return match.group(1) if match else super()._om_box(report_line)

    def _om_line_expressions(self, report_line):
        # the headings of the UK tax report (VAT Calculations...) add up their boxes: sections of the return
        if report_line.children_ids:
            return {}
        return super()._om_line_expressions(report_line)

    @api.model
    def _om_is_input(self, expressions):
        """Box 6 adds its own grids of sales and of reverse charge purchases: it is a box of the books, not a
        total of other boxes."""
        if super()._om_is_input(expressions):
            return True
        if not expressions:
            return False
        for expression in expressions.values():
            if expression.engine == 'tax_tags':
                continue
            if expression.engine != 'aggregation':
                return False
            code = expression.report_line_id.code
            terms = TERM.findall(expression.formula or '')
            if not code or not terms or any(term_code != code for term_code, _label in terms):
                return False
        return True

    def _om_box_items(self, report_line, evaluator=None):
        found = super()._om_box_items(report_line, evaluator)
        if found:
            return found
        # box 6: the grids of its sub-expressions
        Tag = self.env['account.account.tag']
        country = self._om_report().country_id or self.company_id.account_fiscal_country_id
        evaluator = evaluator or self._om_evaluator()
        for expression in report_line.expression_ids.filtered(lambda expression: expression.engine == 'tax_tags'):
            tags = Tag._get_tax_tags(expression.formula, country.id)
            if not tags:
                continue
            sign = -1 if expression.formula.startswith('-') else 1
            items = self.env['account.move.line'].search(
                evaluator._domain(expression.date_scope) & Domain('tax_tag_ids', 'in', tags.ids),
                order='date, move_id, id')
            found += [(item, 'base', sign * item.balance) for item in items]
        return found

    def _om_xlsx_filename(self):
        self.ensure_one()
        return 'VAT_Return_%s_%s.xlsx' % (vrn_digits(self.company_id.vat) or self.company_id.id,
                                          self.date_to.strftime('%Y%m'))

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'period_key'}

    # ------------------------------------------------------------------
    # Figures: rounding and the Flat Rate Scheme
    # ------------------------------------------------------------------

    @api.model
    def _uk_round_pounds(self, amount):
        """Whole pounds, the pence dropped. UNCONFIRMED: VAT Notice 700/12 and the HMRC API only say "whole
        pounds" for boxes 6 to 9; the pence are dropped rather than rounded to the nearest pound."""
        # rounded to the penny first, so that 99.999999 is not taken as 99
        return float(math.trunc(float_round(amount, precision_digits=2)))

    def _om_books(self):
        """The figures of the books, as HMRC takes them: boxes 1 to 5 in pounds and pence, boxes 6 to 9 in whole
        pounds, and the Flat Rate Scheme of the company applied to boxes 1, 4 and 6."""
        books = super()._om_books()
        by_box = {self._om_box(report_line): values for report_line, values in books.items()
                  if values and 'base' in values}
        raw = {box: values['base'] for box, values in by_box.items()}
        flat = self._uk_flat_rate(raw)
        if flat:
            raw.update(flat['boxes'])
        currency = self.currency_id
        for box, values in by_box.items():
            if box in POUND_BOXES:
                values['base'] = self._uk_round_pounds(raw.get(box, 0.0))
            elif box in ('1', '2', '4'):
                values['base'] = currency.round(raw.get(box, 0.0))
        # the totals follow the boxes
        if '3' in by_box:
            by_box['3']['base'] = currency.round(by_box.get('1', {}).get('base', 0.0)
                                                 + by_box.get('2', {}).get('base', 0.0))
        if '5' in by_box:
            by_box['5']['base'] = currency.round(by_box.get('3', {}).get('base', 0.0)
                                                 - by_box.get('4', {}).get('base', 0.0))
        return books

    def _uk_flat_rate(self, raw):
        """Flat Rate Scheme (VAT Notice 733): box 1 = flat rate x VAT-inclusive turnover (+ the output VAT that is
        not on sales: reverse charge, postponed import VAT), box 6 = that turnover (+ the reverse charge purchases
        in box 6), box 4 = the VAT of capital goods only. {'boxes': {box: amount}, 'turnover', 'rate'} or None.

        UNCONFIRMED: the treatment of reverse charge and import VAT under the scheme, to check with a UK
        accountant."""
        self.ensure_one()
        company = self.company_id
        if not company.om_uk_vat_flat_rate:
            return None
        report = self._om_report()
        evaluator = self._om_evaluator()
        sales_net = evaluator._term(report.id, 'UKTAX_6', 'sale') or 0.0
        sales_vat = self._uk_sales_vat(evaluator)
        turnover = sales_net + sales_vat
        rate = company.om_uk_vat_flat_rate_percent or 0.0
        return {
            'boxes': {
                '1': turnover * rate / 100.0 + raw.get('1', 0.0) - sales_vat,
                '4': self._uk_capital_goods_vat(evaluator),
                '6': turnover + (evaluator._term(report.id, 'UKTAX_6', 'purchase') or 0.0),
            },
            'turnover': turnover,
            'rate': rate,
        }

    def _uk_box_tags(self, code):
        report = self._om_report()
        country = report.country_id or self.company_id.account_fiscal_country_id
        Tag = self.env['account.account.tag']
        expressions = report.line_ids.filtered(lambda line: line.code == code).expression_ids.filtered(
            lambda expression: expression.engine == 'tax_tags')
        return Tag.union([Tag._get_tax_tags(expression.formula, country.id) for expression in expressions])

    def _uk_sales_vat(self, evaluator):
        """The VAT charged on the sales of the period: the box 1 grid on the tax lines of sale taxes."""
        tags = self._uk_box_tags('UKTAX_1')
        if not tags:
            return 0.0
        domain = (evaluator._domain('strict_range') & Domain('tax_tag_ids', 'in', tags.ids)
                  & Domain('tax_line_id.type_tax_use', '=', 'sale'))
        [balance] = self.env['account.move.line']._read_group(domain, [], ['balance:sum'])[0]
        return -(balance or 0.0)

    def _uk_capital_goods_vat(self, evaluator):
        """Flat Rate Scheme: the VAT of the purchases of capital goods of 2,000 GBP or more, VAT included, in the
        period. A purchase is a vendor bill; its capital goods are its lines on fixed asset accounts, their VAT the
        share of the box 4 VAT of the bill that their amount bears.

        UNCONFIRMED: one bill is taken as one purchase, and the VAT of the bill is shared out by amount when it
        also holds other goods or services."""
        tags = self._uk_box_tags('UKTAX_4')
        if not tags:
            return 0.0
        capital_lines = self.env['account.move.line'].search(evaluator._domain('strict_range') & Domain([
            ('account_id.account_type', 'in', CAPITAL_ACCOUNT_TYPES),
            ('tax_ids', '!=', False),
            ('move_id.move_type', 'in', ('in_invoice', 'in_refund', 'in_receipt')),
        ]))
        total = 0.0
        for move, lines in capital_lines.grouped('move_id').items():
            vat = sum(line.balance for line in move.line_ids if line.tax_line_id and line.tax_tag_ids & tags)
            base = sum(line.balance for line in move.line_ids if line.tax_ids and line.display_type == 'product')
            if not base:
                continue
            capital = sum(lines.mapped('balance'))
            capital_vat = vat * capital / base
            if abs(capital + capital_vat) >= FRS_CAPITAL_LIMIT:
                total += capital_vat
        return total

    def action_compute(self):
        result = super().action_compute()
        for record in self:
            flat = record._uk_flat_rate({})
            record.with_context(**{record._om_compute_key: True}).write({
                'flat_rate': bool(flat),
                'flat_rate_percent': flat['rate'] if flat else 0.0,
                'flat_rate_turnover': record.currency_id.round(flat['turnover']) if flat else 0.0,
            })
        return result

    def _uk_boxes(self):
        """{box: figure} of the return, box 5 signed (negative: repayment)."""
        self.ensure_one()
        figures = dict.fromkeys(BOXES, 0.0)
        for line in self.line_ids:
            if line.box in figures and line.has_base:
                figures[line.box] = line.base
        return figures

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

        if company.vat and not VRN_PATTERN.match(re.sub(r'\s', '', company.vat.upper())):
            add('warning', 'vrn_format', _("The VAT registration number %(vrn)s of %(company)s does not look like a "
                                           "UK one (9 digits, GB prefix optional).", vrn=company.vat,
                                           company=company.name), partner=company.partner_id)
        if not self.period_key:
            add('info', 'period_key', _("No period key: MTD software and HMRC need the key of the obligation of the "
                                        "period (for example 26A1)."))
        if company.om_uk_vat_flat_rate and not company.om_uk_vat_flat_rate_percent:
            add('error', 'flat_rate', _("Flat Rate Scheme without a flat rate: set it in the Accounting settings."))
        boxes = self._uk_boxes() if self.line_ids else {}
        for box in POUND_BOXES:
            amount = boxes.get(box, 0.0)
            if amount != int(amount):
                add('error', 'whole_pounds', _("Box %(box)s is in whole pounds, without pence.", box=box))
        if (company.root_id.chart_template or '') != 'xi':
            used = [box for box in NI_BOXES if boxes.get(box)]
            if used:
                add('warning', 'ni_boxes', _(
                    "Boxes %(boxes)s are for goods moved between Northern Ireland and the EU, but %(company)s is not "
                    "on the Northern Ireland chart of accounts: check the taxes of these documents.",
                    boxes=', '.join(used), company=company.name))
        # cash accounting (VAT Notice 731): taxes based on payment (cash basis) for the domestic supplies
        if company.tax_exigibility:
            taxes = self._uk_cash_taxes_to_check()
            if taxes:
                add('warning', 'cash_accounting', _(
                    "Cash basis is on: if the company uses the cash accounting scheme, these taxes are still due on "
                    "the invoice date, not on payment: %(taxes)s.", taxes=', '.join(taxes.mapped('name'))))
        # corrections of earlier returns above the limit go to HMRC on form VAT652
        corrections = self.adjustment_ids.filtered(lambda adjustment: adjustment.reason == 'correction')
        if corrections:
            limit = max(CORRECTION_LIMIT, min(abs(boxes.get('6', 0.0)) / 100.0, CORRECTION_CEILING))
            net = abs(sum(corrections.mapped('base')))
            if net > limit:
                add('warning', 'correction_limit', _(
                    "The corrections of earlier returns (%(amount)s) are above %(limit)s: they are reported to HMRC "
                    "separately (form VAT652), not on this return.",
                    amount=self._uk_money(net), limit=self._uk_money(limit)))
        if self.flat_rate:
            add('info', 'flat_rate_used', _(
                "Flat Rate Scheme at %(rate)s %%: box 1 is the flat rate of %(turnover)s; the journal items of box 1 "
                "are the VAT charged on the invoices.", rate=self.flat_rate_percent,
                turnover=self._uk_money(self.flat_rate_turnover)))
        return checks

    def _uk_money(self, amount):
        return '%s %s' % (self.currency_id.name, '{:,.2f}'.format(amount))

    def _uk_cash_taxes_to_check(self):
        """The domestic sale and purchase taxes still due on the invoice date (not based on payment). Reverse
        charge and postponed import VAT stay outside the cash accounting scheme (VAT Notice 731)."""
        self.ensure_one()
        taxes = self.env['account.tax'].sudo().search([
            ('company_id', 'child_of', self.company_id.id), ('type_tax_use', 'in', ('sale', 'purchase')),
            ('amount_type', '=', 'percent'), ('amount', '>', 0), ('tax_exigibility', '!=', 'on_payment')])
        return taxes.filtered(lambda tax: not tax.invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == 'tax' and line.factor_percent < 0))

    # ------------------------------------------------------------------
    # The bridging file (Making Tax Digital through bridging software)
    # ------------------------------------------------------------------

    def _uk_file_rows(self):
        """The rows of the bridging file: a header (company, VRN, period), then one row per box, box 5 positive.

        UNCONFIRMED: HMRC publishes no layout for bridging files; each bridging tool maps the cells it reads.
        This layout (one box per row, amounts as plain numbers) is ours."""
        self.ensure_one()
        boxes = self._uk_boxes()
        names = {line.box: BOX_NAME.sub('', line.name).strip() for line in self.line_ids if line.box in boxes}
        rows = [
            ['UK VAT Return'],
            ['Company', self.company_id.name],
            ['VRN', vrn_digits(self.company_id.vat)],
            ['Period key', self.period_key or ''],
            ['Period start', fields.Date.to_string(self.date_from)],
            ['Period end', fields.Date.to_string(self.date_to)],
            [],
            ['Box', 'Description', 'Value'],
        ]
        for box in BOXES:
            amount = abs(boxes[box]) if box == '5' else boxes[box]
            rows.append([box, names.get(box, ''), int(amount) if box in POUND_BOXES else round(amount, 2)])
        rows.append([])
        rows.append(['Box 5 is', 'a repayment due to the company' if self.repayment else 'a payment due to HMRC'])
        return rows

    def _uk_csv(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator='\r\n')
        for row in self._uk_file_rows():
            writer.writerow(['%.2f' % cell if isinstance(cell, float) else cell for cell in row])
        return buffer.getvalue().encode('utf-8')

    def action_export_csv(self):
        """The bridging file: VAT Notice 700/22 counts the export and import of files as a digital link."""
        self.ensure_one()
        if not self.compute_date:
            raise UserError(self.env._("Compute the return first."))
        filename = 'VAT_%s_%s_%s.csv' % (vrn_digits(self.company_id.vat) or 'return',
                                         self.date_from.strftime('%Y%m%d'), self.date_to.strftime('%Y%m%d'))
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'raw': self._uk_csv(), 'res_model': self._name, 'res_id': self.id,
            'mimetype': 'text/csv',
        })
        self.message_post(body=self.env._("Bridging file %(name)s exported.", name=filename),
                          attachment_ids=attachment.ids)
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def _om_export_data(self):
        data = super()._om_export_data()
        _ = self.env._
        extra = [_("Box 5 is %(kind)s.", kind=_("a repayment due to the company") if self.repayment
                   else _("a payment due to HMRC"))]
        if self.period_key:
            extra.append(_("Period key: %(key)s", key=self.period_key))
        if self.flat_rate:
            extra.append(_("Flat Rate Scheme at %(rate)s %% of a turnover of %(turnover)s.",
                           rate=self.flat_rate_percent, turnover=self._uk_money(self.flat_rate_turnover)))
        if self.line_ids:
            data['boxes'] += [{'box': '', 'name': name, 'level': 0, 'section': section, 'manual': False, 'note': '',
                               'base': None, 'tax': None, 'adjustment': None}
                              for name, section in [(_("HMRC"), True)] + [(text, False) for text in extra]]
        columns = {**data['labels']['columns'], 'base': _("Value")}
        data['labels'].update(columns=columns, base=columns['base'], vat=_("VRN"), reference=_("HMRC Receipt"),
                              sheet_return=_("VAT Return"))
        return data

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_uk_vat.action_report_vat_return').report_action(self)


class OmL10nUkVatReturnLine(models.Model):
    _name = 'om.l10n.uk.vat.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'UK VAT Return Box'

    return_id = fields.Many2one('om.l10n.uk.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    base = fields.Monetary(string='Value')


class OmL10nUkVatAdjustment(models.Model):
    _name = 'om.l10n.uk.vat.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'UK VAT Return Adjustment'

    return_id = fields.Many2one('om.l10n.uk.vat.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.uk.vat.return.line', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")
    base = fields.Monetary(string='Value', help="Added to the box; negative to reduce it.")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nUkVatCheck(models.Model):
    _name = 'om.l10n.uk.vat.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'UK VAT Return Check'

    return_id = fields.Many2one('om.l10n.uk.vat.return', string='Return', required=True, ondelete='cascade',
                                index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')
