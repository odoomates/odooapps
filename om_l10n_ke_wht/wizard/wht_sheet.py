"""The iTax withholding sheet: the income tax withheld from the payments of a period, one row per payment and tax,
in CSV, to declare the withholdings on iTax and pay them with their payment registration numbers.

The columns are those the withholding declaration on iTax asks for (PIN and name of the withholdee, nature of the
transaction, date of payment, invoice number, gross amount, rate, tax withheld); the order of the columns is not
checked against a bulk upload template of KRA (UNCONFIRMED). The remittance deadline is not computed: KRA sources
give the 20th of the next month and, since the Finance Act 2023, five working days after the deduction for some
payments (UNCONFIRMED)."""
import csv
import io

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

COLUMNS = ['PIN of Withholdee', 'Name of Withholdee', 'Nature of Transaction', 'Date of Payment', 'Invoice Number',
           'Gross Amount (Ksh)', 'Rate (%)', 'Tax Withheld (Ksh)']


class OmL10nKeWhtSheet(models.TransientModel):
    _name = 'om.l10n.ke.wht.sheet'
    _description = 'Kenya iTax Withholding Sheet'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    date_from = fields.Date(string='From', required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string='To', required=True, default=lambda self: fields.Date.context_today(self))
    line_count = fields.Integer(string='Withholdings', compute='_compute_lines')
    total = fields.Float(string='Tax Withheld', compute='_compute_lines', digits=(16, 2))
    missing_pin = fields.Text(string='Withholdees without a PIN', compute='_compute_lines')
    sheet_file = fields.Binary(string='Withholding Sheet', readonly=True, attachment=False)
    sheet_filename = fields.Char(readonly=True)

    @api.depends('company_id', 'date_from', 'date_to')
    def _compute_lines(self):
        for wizard in self:
            lines = wizard._om_ke_lines()
            wizard.line_count = len(lines)
            wizard.total = sum(lines.mapped('amount'))
            partners = lines.payment_id.partner_id.commercial_partner_id.filtered(lambda partner: not partner.vat)
            wizard.missing_pin = '\n'.join(partners.mapped('display_name')) or False

    def _om_ke_lines(self):
        """The withholding lines of the Kenyan income tax withholding taxes on the posted payments of the period."""
        self.ensure_one()
        if not self.company_id or not self.date_from or not self.date_to:
            return self.env['account.payment.withholding.line']
        return self.env['account.payment.withholding.line'].search([
            ('company_id', 'child_of', self.company_id.id), ('tax_id.om_ke_wht_type', '!=', False),
            ('payment_id.state', 'not in', ('draft', 'canceled')),
            ('payment_id.date', '>=', self.date_from), ('payment_id.date', '<=', self.date_to),
        ]).sorted(lambda line: (line.payment_id.date, line.payment_id.id, line.id))

    def _om_ke_rows(self):
        types = dict(self.env['account.tax']._fields['om_ke_wht_type']._description_selection(self.env))
        rows = []
        for line in self._om_ke_lines():
            payment = line.payment_id
            partner = payment.partner_id.commercial_partner_id
            bills = payment.reconciled_bill_ids
            rows.append([
                (partner.vat or '').strip(), partner.name, types.get(line.tax_id.om_ke_wht_type, ''),
                payment.date.strftime('%d/%m/%Y'), ', '.join(bill.ref or bill.name for bill in bills),
                '%.2f' % abs(line.base_amount), ('%.2f' % abs(line.tax_id.amount)).rstrip('0').rstrip('.'),
                '%.2f' % abs(line.amount),
            ])
        return rows

    def action_export(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(self.env._("The period ends before it starts."))
        rows = self._om_ke_rows()
        if not rows:
            raise UserError(self.env._("No income tax was withheld from the payments of the period."))
        text = io.StringIO()
        writer = csv.writer(text, lineterminator='\r\n')
        writer.writerow(COLUMNS)
        writer.writerows(rows)
        filename = 'WHT_%s_%s_%s.csv' % (
            ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or self.company_id.id,
            self.date_from.strftime('%Y%m%d'), self.date_to.strftime('%Y%m%d'))
        self.write({'sheet_file': BinaryBytes(text.getvalue().encode('utf-8-sig'), filename),
                    'sheet_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/sheet_file/%s?download=true' % (self._name, self.id, filename),
            'target': 'self',
        }
