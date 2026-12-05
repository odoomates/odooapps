import csv
import io

import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

# the threshold from which banks ask for the details of a cheque under the Positive Pay System
POSITIVE_PAY_THRESHOLD = 50000.0
HEADER = ['Account Number', 'Cheque Number', 'Cheque Date', 'Amount', 'Payee Name']


class OmL10nInPositivePay(models.TransientModel):
    _name = 'om.l10n.in.positive.pay'
    _description = 'Positive Pay File'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    journal_id = fields.Many2one(
        'account.journal', string='Bank Journal', required=True,
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]")
    date_from = fields.Date(string='Cheques From', required=True, default=fields.Date.context_today)
    date_to = fields.Date(string='Cheques To', required=True, default=fields.Date.context_today)
    min_amount = fields.Float(
        string='From Amount', default=POSITIVE_PAY_THRESHOLD, digits=(16, 2),
        help="Cheques of this amount and above: banks ask for the cheques of Rs 50,000 and above, some make it "
             "mandatory from Rs 5,00,000.")
    only_new = fields.Boolean(
        string='Only Cheques Not Sent Yet', default=True,
        help="Leaves out the cheques already written to a Positive Pay file.")
    file_format = fields.Selection([('xlsx', 'Excel'), ('csv', 'CSV')], string='File', required=True, default='xlsx')
    data_file = fields.Binary(string='Positive Pay File', readonly=True, attachment=False)
    data_file_name = fields.Char(readonly=True)
    payment_count = fields.Integer(string='Cheques', readonly=True)

    @api.onchange('company_id')
    def _onchange_company_id(self):
        if self.journal_id.company_id != self.company_id:
            self.journal_id = self.env['account.journal'].search([
                ('type', '=', 'bank'), ('company_id', '=', self.company_id.id)], limit=1)

    def _get_payments(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('The start date is after the end date.'))
        domain = self.env['om.l10n.in.cheque.register']._cheque_domain(self.company_id, self.journal_id) + [
            ('state', 'not in', ('draft', 'canceled', 'rejected')),
            ('is_sent', '=', True),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('amount', '>=', self.min_amount),
        ]
        if self.only_new:
            domain.append(('om_in_positive_pay_date', '=', False))
        return self.env['account.payment'].search(domain, order='date, check_number, id')

    def _get_rows(self, payments):
        """ :return: the header and one row per cheque """
        rows = [list(HEADER)]
        for payment in payments:
            rows.append([
                payment.journal_id.bank_account_id.account_number or '',
                payment.check_number or '',
                payment.date.strftime('%d/%m/%Y'),
                '%.2f' % payment.amount,
                payment.partner_id.name or '',
            ])
        return rows

    def _build_csv(self, rows):
        output = io.StringIO()
        writer = csv.writer(output, lineterminator='\r\n')
        writer.writerows(rows)
        return output.getvalue().encode('utf-8')

    def _build_xlsx(self, rows):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Positive Pay')
        bold = workbook.add_format({'bold': True})
        text = workbook.add_format({'num_format': '@'})
        amount = workbook.add_format({'num_format': '0.00'})
        for col, width in enumerate((22, 15, 13, 15, 40)):
            sheet.set_column(col, col, width)
        sheet.write_row(0, 0, rows[0], bold)
        for row_index, row in enumerate(rows[1:], start=1):
            sheet.write_string(row_index, 0, row[0], text)
            sheet.write_string(row_index, 1, row[1], text)
            sheet.write_string(row_index, 2, row[2], text)
            sheet.write_number(row_index, 3, float(row[3]), amount)
            sheet.write_string(row_index, 4, row[4], text)
        workbook.close()
        return output.getvalue()

    def action_export(self):
        self.ensure_one()
        if not self.journal_id.bank_account_id.account_number:
            raise UserError(_('Set the bank account of the journal %s: its number goes in the file.',
                              self.journal_id.name))
        payments = self._get_payments()
        if not payments:
            raise UserError(_('No cheque to send for these choices.'))
        rows = self._get_rows(payments)
        name = 'positive_pay_%s_%s_%s.%s' % (
            self.journal_id.code, self.date_from.strftime('%Y%m%d'), self.date_to.strftime('%Y%m%d'),
            self.file_format)
        content = self._build_xlsx(rows) if self.file_format == 'xlsx' else self._build_csv(rows)
        payments.write({'om_in_positive_pay_date': fields.Date.context_today(self)})
        self.write({
            'data_file': BinaryBytes(content, name),
            'data_file_name': name,
            'payment_count': len(payments),
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'name': _('Positive Pay File'),
        }
