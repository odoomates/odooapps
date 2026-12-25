from odoo import fields, models
from odoo.tools import format_date


class OmWhatsappBotStep(models.Model):
    _inherit = 'om.whatsapp.bot.step'

    document_kind = fields.Selection(selection_add=[('delivery', 'Deliveries')], ondelete={'delivery': 'set null'})

    def _documents_delivery(self, partners):
        """ The deliveries of their orders. One that goes to them for the
        order of somebody else (a gift) is not theirs to see. """
        Picking = self.env['stock.picking']
        domain = [('partner_id', 'in', partners.ids)]
        if 'sale_id' in Picking._fields:
            domain = ['|', ('sale_id.partner_id', 'in', partners.ids), '&', ('sale_id', '=', False), *domain]
        return Picking.search([
            *domain, ('company_id', '=', self.bot_id.company_id.id),
            ('picking_type_id.code', '=', 'outgoing'), ('state', 'in', ('waiting', 'confirmed', 'assigned', 'done')),
        ], order='scheduled_date desc, id desc', limit=self.document_limit)

    def _document_values_delivery(self, picking):
        if picking.state == 'done':
            status, date = self.env._("Shipped"), picking.date_done
        else:
            status, date = self.env._("Planned"), picking.scheduled_date
        lines = []
        if picking.origin:
            lines.append(self.env._("Order: %(order)s", order=picking.origin))
        if 'carrier_tracking_ref' in picking._fields and picking.carrier_tracking_ref:
            lines.append(self.env._("Tracking: %(reference)s", reference=picking.carrier_tracking_ref))
        return {
            'title': picking.name, 'description': f'{format_date(self.env, date)} - {status}', 'lines': lines,
        }

    def _document_link_delivery(self, picking):
        """ The page of the carrier: Odoo has no portal page of a delivery. """
        url = 'carrier_tracking_url' in picking._fields and picking.carrier_tracking_url
        # some carriers give a list of parcels rather than one address
        return url if url and url.startswith('http') else False

    def _document_pdf_delivery(self, picking):
        return self._report_pdf('stock.action_report_delivery', picking)
