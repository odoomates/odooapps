from odoo import fields, models
from odoo.tools import format_amount, format_date


class OmWhatsappBotStep(models.Model):
    _inherit = 'om.whatsapp.bot.step'

    document_kind = fields.Selection(
        selection_add=[('order', 'Quotations and Orders')], ondelete={'order': 'set null'})

    def _documents_order(self, partners):
        return self.env['sale.order'].search([
            ('partner_id', 'in', partners.ids), ('company_id', '=', self.bot_id.company_id.id),
            ('state', 'in', ('sent', 'sale')),
        ], order='date_order desc, id desc', limit=self.document_limit)

    def _document_values_order(self, order):
        # not the labels of the users: a customer reads an order, not a "Sales Order"
        status = self.env._("Confirmed") if order.state == 'sale' else self.env._("Quotation")
        amount = format_amount(self.env, order.amount_total, order.currency_id)
        return {
            'title': order.name,
            'description': f'{format_date(self.env, order.date_order)} - {status} - {amount}',
        }

    def _document_link_order(self, order):
        return order.get_base_url() + order.get_portal_url()

    def _document_pdf_order(self, order):
        return self._report_pdf('sale.action_report_saleorder', order)
