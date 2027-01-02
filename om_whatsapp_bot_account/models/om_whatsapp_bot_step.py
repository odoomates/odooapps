from odoo import fields, models
from odoo.tools import format_amount, format_date


class OmWhatsappBotStep(models.Model):
    _inherit = 'om.whatsapp.bot.step'

    document_kind = fields.Selection(selection_add=[('invoice', 'Invoices')], ondelete={'invoice': 'set null'})

    def _documents_invoice(self, partners):
        return self.env['account.move'].search([
            ('partner_id', 'in', partners.ids), ('company_id', '=', self.bot_id.company_id.id),
            ('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '=', 'posted'),
        ], order='invoice_date desc, id desc', limit=self.document_limit)

    def _document_values_invoice(self, invoice):
        if invoice.move_type == 'out_refund':
            status = self.env._("Credit Note")
        elif invoice.payment_state in ('paid', 'in_payment', 'reversed'):
            status = self.env._("Paid")
        elif invoice.payment_state == 'partial':
            status = self.env._("Partially Paid")
        else:
            status = self.env._("To Pay")
        amount = format_amount(self.env, invoice.amount_total, invoice.currency_id)
        lines = []
        if status in (self.env._("To Pay"), self.env._("Partially Paid")):
            lines.append(self.env._(
                "To pay: %(amount)s", amount=format_amount(self.env, invoice.amount_residual, invoice.currency_id)))
            if invoice.invoice_date_due:
                lines.append(self.env._("Due on %(date)s", date=format_date(self.env, invoice.invoice_date_due)))
        return {
            'title': invoice.name,
            'description': f'{format_date(self.env, invoice.invoice_date)} - {status} - {amount}',
            'lines': lines,
        }

    def _document_link_invoice(self, invoice):
        return invoice.get_base_url() + invoice.get_portal_url()

    def _document_pdf_invoice(self, invoice):
        return self._report_pdf('account.account_invoices', invoice)
