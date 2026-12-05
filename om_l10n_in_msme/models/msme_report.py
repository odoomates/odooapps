import io

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes


class OmL10nInMsmeReport(models.AbstractModel):
    """Common parts of the MSME reports: company, financial year, Excel export."""
    _name = 'om.l10n.in.msme.report'
    _description = 'MSME Report'
    _check_company_auto = True

    @api.model
    def _default_year(self):
        today = fields.Date.context_today(self)
        return today.year if today.month >= 4 else today.year - 1

    name = fields.Char(string="Name", compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', string="Company", required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(
        string="Financial Year Ending", required=True, default=_default_year,
        help="Calendar year of the 31 March closing the financial year (2026 = FY 2025-26).")
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], string="Status", default='draft',
                             required=True, copy=False)
    compute_date = fields.Datetime(string="Computed On", readonly=True, copy=False)
    xlsx_file = fields.Binary(string="Excel File", readonly=True, copy=False, attachment=True)
    xlsx_filename = fields.Char(string="Excel File Name", readonly=True, copy=False)

    def _compute_name(self):
        raise NotImplementedError

    @api.model
    def _fy_label(self, year):
        return 'FY %s-%02d' % (year - 1, year % 100)

    def _om_bills(self, domain):
        """Posted bills of covered or applicable MSME suppliers of the company (as superuser: reports read
        the payments and partners of the bills only to compute their figures)."""
        self.ensure_one()
        return self.env['account.move'].sudo().search([
            ('company_id', '=', self.company_id.id),
            ('move_type', '=', 'in_invoice'),
            ('state', '=', 'posted'),
            ('om_msme_applicable', '=', True),
        ] + domain, order='om_msme_due_date, id')

    def _om_check_draft(self):
        if self.filtered(lambda report: report.state == 'done'):
            raise UserError(_("Set the report back to draft first."))

    def action_done(self):
        self.write({'state': 'done'})

    def action_draft(self):
        self.write({'state': 'draft'})

    def _om_xlsx_rows(self):
        """(sheet title, header labels, rows, column kinds) of the Excel file; kinds: 'text', 'date', 'amount'
        (totalled), 'money' (not totalled), 'int'."""
        raise NotImplementedError

    def _om_xlsx_filename(self):
        raise NotImplementedError

    def action_export_xlsx(self):
        self.ensure_one()
        title, headers, rows, kinds = self._om_xlsx_rows()
        if not rows:
            raise UserError(_("There is nothing to export: compute the report first."))
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = book.add_worksheet(title[:31])
        bold = book.add_format({'bold': True, 'bg_color': '#E9E2EE', 'border': 1, 'text_wrap': True})
        formats = {
            'text': book.add_format({'border': 1}),
            'date': book.add_format({'border': 1, 'num_format': 'dd-mm-yyyy'}),
            'amount': book.add_format({'border': 1, 'num_format': '#,##0.00'}),
            'money': book.add_format({'border': 1, 'num_format': '#,##0.00'}),
            'int': book.add_format({'border': 1, 'num_format': '0'}),
        }
        sheet.write(0, 0, '%s - %s' % (title, self.company_id.name), book.add_format({'bold': True}))
        for col, label in enumerate(headers):
            sheet.write(2, col, label, bold)
            sheet.set_column(col, col, 14 if kinds[col] != 'text' else 24)
        for row_index, row in enumerate(rows, start=3):
            for col, value in enumerate(row):
                kind = kinds[col]
                if value in (False, None, ''):
                    sheet.write_blank(row_index, col, None, formats[kind])
                elif kind == 'date':
                    sheet.write_datetime(row_index, col, fields.Datetime.to_datetime(value), formats[kind])
                elif kind in ('amount', 'money', 'int'):
                    sheet.write_number(row_index, col, value, formats[kind])
                else:
                    sheet.write_string(row_index, col, str(value), formats[kind])
        totals = [col for col, kind in enumerate(kinds) if kind == 'amount']
        if totals:
            last = len(rows) + 3
            sheet.write(last, 0, _("Total"), bold)
            for col in totals:
                sheet.write_number(last, col, sum(row[col] or 0.0 for row in rows), formats['amount'])
        book.close()
        name = self._om_xlsx_filename()
        self.write({'xlsx_file': BinaryBytes(output.getvalue(), name), 'xlsx_filename': name})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (self._name, self.id, name),
            'target': 'self',
        }
