"""The data of the sworn statement DJ 1879 of a commercial year (retenciones efectuadas conforme a los artículos 42
N° 2 y 48 de la LIR): one row per provider of fees (section B), with the RUT, the name, the fees of the year (not
updated), the amount withheld and the amount withheld updated to 31 December with the factors of the SII, the months
with fees (the "X" of the column "Período al cual corresponden las rentas") and the amount withheld month by month;
then the totals of the summary (total of cases, total fees not updated, total withheld updated).

The file is a working paper to fill in the statement on the SII site (or the SII import template): its column order
is ours, not an SII layout. Directors' fees (article 48), Easter Island payments and the 3 % loan withholding are
not included."""
import csv
import io

import xlsxwriter

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

MONTH_LABELS = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']


class OmL10nClDj1879(models.TransientModel):
    _name = 'om.l10n.cl.dj1879'
    _description = 'Chile DJ 1879 Data'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(string='Commercial Year', required=True,
                          default=lambda self: fields.Date.context_today(self).year - 1)
    line_ids = fields.One2many('om.l10n.cl.dj1879.line', 'wizard_id', string='Providers')
    case_count = fields.Integer(string='Cases', compute='_compute_totals')
    total_gross = fields.Monetary(string='Fees (not updated)', compute='_compute_totals')
    total_withheld = fields.Monetary(string='Withheld', compute='_compute_totals')
    total_updated = fields.Monetary(string='Withheld (updated)', compute='_compute_totals')
    missing_factors = fields.Char(string='Months without a factor', compute='_compute_totals')
    missing_rut = fields.Text(string='Providers without a RUT', compute='_compute_totals')
    export_file = fields.Binary(string='File', readonly=True, attachment=False)
    export_filename = fields.Char(readonly=True)

    @api.depends('line_ids.gross', 'line_ids.withheld', 'line_ids.updated', 'year')
    def _compute_totals(self):
        for wizard in self:
            lines = wizard.line_ids
            wizard.case_count = len(lines)
            wizard.total_gross = sum(lines.mapped('gross'))
            wizard.total_withheld = sum(lines.mapped('withheld'))
            wizard.total_updated = sum(lines.mapped('updated'))
            factors = self.env['om.l10n.cl.update.factor']._om_cl_factors(wizard.year)
            months = sorted({month for line in lines for month in line._om_cl_months()} - set(factors))
            wizard.missing_factors = ', '.join(MONTH_LABELS[month - 1] for month in months) or False
            wizard.missing_rut = '\n'.join(lines.filtered(lambda line: not line.vat).mapped('partner_id.name')) \
                or False

    def _om_cl_rows(self):
        """{partner: {month: (fees, withheld)}} of the posted documents of the year carrying the withholding."""
        self.ensure_one()
        rows = {}
        self.env.flush_all()
        for row in self.env['om.l10n.cl.honorarios.report'].search([
                ('company_id', 'child_of', self.company_id.id),
                ('date', '>=', '%04d-01-01' % self.year), ('date', '<=', '%04d-12-31' % self.year)]):
            months = rows.setdefault(row.partner_id, {})
            gross, withheld = months.get(row.date.month, (0.0, 0.0))
            months[row.date.month] = (gross + row.gross, withheld + row.withheld)
        return rows

    def action_compute(self):
        self.ensure_one()
        if not 2000 <= self.year <= 2100:
            raise UserError(self.env._("Give the commercial year (e.g. 2026)."))
        factors = self.env['om.l10n.cl.update.factor']._om_cl_factors(self.year)
        currency = self.company_id.currency_id
        self.line_ids.unlink()
        vals_list = []
        for partner, months in sorted(self._om_cl_rows().items(), key=lambda item: (item[0].vat or '', item[0].id)):
            values = {'wizard_id': self.id, 'partner_id': partner.id, 'vat': partner.vat or False}
            for month in range(1, 13):
                values['m%02d' % month] = currency.round(months.get(month, (0.0, 0.0))[1])
            values['gross'] = currency.round(sum(gross for gross, _withheld in months.values()))
            values['withheld'] = currency.round(sum(withheld for _gross, withheld in months.values()))
            values['updated'] = currency.round(sum(
                withheld * factors.get(month, 1.0) for month, (_gross, withheld) in months.items()))
            vals_list.append(values)
        self.env['om.l10n.cl.dj1879.line'].create(vals_list)
        return self._om_cl_reopen()

    def _om_cl_reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new', 'name': self.env._("DJ 1879 Data")}

    def _om_cl_table(self):
        """(header, rows, totals) of the file."""
        header = [self.env._("RUT"), self.env._("Name"), self.env._("Fees (not updated)"), self.env._("Withheld"),
                  self.env._("Withheld updated (art. 42 N° 2)")]
        header += [self.env._("Period %(month)s", month=label) for label in MONTH_LABELS]
        header += [self.env._("Withheld %(month)s", month=label) for label in MONTH_LABELS]
        header += [self.env._("Certificate number")]
        rows = []
        for line in self.line_ids:
            months = line._om_cl_months()
            rows.append([line.vat or '', line.partner_id.name or '', line.gross, line.withheld, line.updated]
                        + ['X' if month in months else '' for month in range(1, 13)]
                        + [line['m%02d' % month] for month in range(1, 13)] + [''])
        totals = [(self.env._("Total cases"), self.case_count),
                  (self.env._("Total fees (not updated)"), self.total_gross),
                  (self.env._("Total withheld updated"), self.total_updated)]
        return header, rows, totals

    def _om_cl_check(self):
        if not self.line_ids:
            raise UserError(self.env._("Compute the data of the year first: no withholding on fees was found."))

    def action_export_xlsx(self):
        self.ensure_one()
        self._om_cl_check()
        header, rows, totals = self._om_cl_table()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('DJ 1879')
        bold = workbook.add_format({'bold': True})
        money = workbook.add_format({'num_format': '#,##0'})
        sheet.write_row(0, 0, header, bold)
        for index, row in enumerate(rows, start=1):
            for column, value in enumerate(row):
                sheet.write(index, column, value, money if isinstance(value, float) else None)
        start = len(rows) + 2
        for offset, (label, value) in enumerate(totals):
            sheet.write(start + offset, 0, label, bold)
            sheet.write(start + offset, 2, value, money)
        sheet.set_column(0, 0, 14)
        sheet.set_column(1, 1, 36)
        sheet.set_column(2, len(header), 14)
        workbook.close()
        return self._om_cl_download(output.getvalue(), 'xlsx')

    def action_export_csv(self):
        self.ensure_one()
        self._om_cl_check()
        header, rows, totals = self._om_cl_table()
        text = io.StringIO()
        writer = csv.writer(text, delimiter=';', lineterminator='\r\n')
        writer.writerow(header)
        for row in rows:
            writer.writerow(['%d' % round(value) if isinstance(value, float) else value for value in row])
        return self._om_cl_download(text.getvalue().encode('utf-8-sig'), 'csv')

    def _om_cl_download(self, content, extension):
        vat = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        filename = 'DJ1879_%s_%s.%s' % (vat, self.year, extension)
        self.write({'export_file': BinaryBytes(content, filename), 'export_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/export_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }


class OmL10nClDj1879Line(models.TransientModel):
    _name = 'om.l10n.cl.dj1879.line'
    _description = 'Chile DJ 1879 Provider'
    _order = 'vat, id'

    wizard_id = fields.Many2one('om.l10n.cl.dj1879', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Provider', required=True)
    vat = fields.Char(string='RUT')
    gross = fields.Monetary(string='Fees (not updated)')
    withheld = fields.Monetary()
    updated = fields.Monetary(string='Withheld (updated)')
    m01 = fields.Monetary(string='Jan')
    m02 = fields.Monetary(string='Feb')
    m03 = fields.Monetary(string='Mar')
    m04 = fields.Monetary(string='Apr')
    m05 = fields.Monetary(string='May')
    m06 = fields.Monetary(string='Jun')
    m07 = fields.Monetary(string='Jul')
    m08 = fields.Monetary(string='Aug')
    m09 = fields.Monetary(string='Sep')
    m10 = fields.Monetary(string='Oct')
    m11 = fields.Monetary(string='Nov')
    m12 = fields.Monetary(string='Dec')
    months = fields.Char(string='Months with Fees', compute='_compute_months')

    def _om_cl_months(self):
        self.ensure_one()
        return [month for month in range(1, 13) if self['m%02d' % month]]

    @api.depends('m01', 'm02', 'm03', 'm04', 'm05', 'm06', 'm07', 'm08', 'm09', 'm10', 'm11', 'm12')
    def _compute_months(self):
        for line in self:
            line.months = ', '.join(MONTH_LABELS[month - 1] for month in line._om_cl_months())
