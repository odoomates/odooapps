from collections import defaultdict

from odoo import _, api, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    mag_shipment_id = fields.Char(string='Magento Shipment', readonly=True, copy=False)

    def _action_done(self):
        res = super()._action_done()
        deliveries = self.filtered(lambda p: p.picking_type_code == 'outgoing' and p.sale_id.mag_store_id)
        deliveries.sale_id._mag_invoice_delivered()
        if self.env.context.get('om_magento_no_ship'):
            return res
        for picking in deliveries.filtered(lambda p: p.sale_id.mag_store_id.shipment_push and not p.mag_shipment_id):
            order = picking.sale_id
            order.mag_store_id._connector_enqueue(
                '_connector_job_mag_ship', {'picking_id': picking.id}, model_name='stock.picking',
                name=_("Ship %(picking)s of #%(number)s in Magento", picking=picking.name,
                       number=order.mag_order_number),
                dedupe_key=f'ship:{picking.id}')
        return res

    @api.model
    def _connector_job_mag_ship(self, job):
        picking = self.browse(job.payload['picking_id']).exists()
        if not picking or picking.mag_shipment_id or not picking.sale_id.mag_order_id:
            return _("Nothing to ship")
        return picking._mag_ship(job.backend)

    def _mag_ship_items(self):
        """ ``[{order_item_id, qty}]``: the Magento items delivered by this picking. """
        self.ensure_one()
        quantities = defaultdict(float)
        for move in self.move_ids.filtered(lambda m: m.state == 'done'):
            line = move.sale_line_id
            if line.mag_line_id:
                quantities[line.mag_line_id] += move.product_uom._compute_quantity(move.quantity, line.product_uom_id)
        return [{'order_item_id': int(item_id), 'qty': qty} for item_id, qty in quantities.items() if qty > 0]

    def _mag_ship(self, store):
        """ Make the shipment of this delivery in Magento, with its tracking number. Gives the picking. """
        self.ensure_one()
        order = self.sale_id
        items = self._mag_ship_items()
        if not items:
            return _("No Magento item in %(picking)s", picking=self.name)
        body = {'items': items, 'notify': store.shipment_notify}
        numbers = self._connector_tracking_numbers()
        if numbers:
            shipping = self.env['om.magento.shipping'].search(
                [('store_id', '=', store.id), ('carrier_id', '=', self.carrier_id.id)], limit=1) \
                if self.carrier_id else self.env['om.magento.shipping']
            # one track per parcel
            body['tracks'] = [{
                'track_number': number,
                'title': self.carrier_id.name or _("Carrier"),
                'carrier_code': shipping.carrier_code or 'custom',
            } for number in numbers]
        shipment_id = store._mag_post(f'order/{order.mag_order_id}/ship', body)
        self.mag_shipment_id = str(shipment_id or '')
        order.message_post(body=_("Shipped in Magento: %(picking)s, shipment %(shipment)s.", picking=self.name,
                                  shipment=self.mag_shipment_id))
        return self
