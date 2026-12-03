from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    mag_store_id = fields.Many2one('om.magento.store', string='Magento Store', readonly=True, copy=False,
                                   index='btree_not_null')
    mag_creditmemo_id = fields.Char(string='Magento Credit Memo', readonly=True, copy=False)
    mag_invoice_id = fields.Char(string='Magento Invoice', readonly=True, copy=False)
    mag_order_id = fields.Many2one('sale.order', compute='_compute_mag_order_id', string='Magento Order')

    @api.depends('invoice_line_ids.sale_line_ids', 'reversed_entry_id')
    def _compute_mag_order_id(self):
        for move in self:
            orders = (move.invoice_line_ids.sale_line_ids.order_id
                      | move.reversed_entry_id.invoice_line_ids.sale_line_ids.order_id)
            move.mag_order_id = orders.filtered('mag_store_id')[:1]

    def _post(self, soft=True):
        posted = super()._post(soft)
        for move in posted.filtered(lambda m: m.move_type == 'out_invoice' and not m.mag_invoice_id):
            orders = move.invoice_line_ids.sale_line_ids.order_id.filtered(
                lambda o: o.mag_store_id.invoice_push and not o.mag_invoiced and o.mag_state != 'canceled')
            for order in orders:
                order.mag_store_id._connector_enqueue(
                    '_connector_job_mag_invoice', {'move_id': move.id, 'order_id': order.id},
                    model_name='account.move', name=_("Invoice #%(number)s in Magento", number=order.mag_order_number),
                    dedupe_key=f'invoice:{order.id}', max_attempts=3)
        # a credit note made in Odoo; those imported from Magento carry their credit memo and are not sent back
        for move in posted.filtered(lambda m: m.move_type == 'out_refund' and not m.mag_creditmemo_id
                                    and m.mag_order_id.mag_store_id.refund_push):
            move._mag_enqueue_refund()
        return posted

    def _mag_enqueue_refund(self):
        self.ensure_one()
        order = self.mag_order_id
        return order.mag_store_id._connector_enqueue(
            '_connector_job_mag_refund', {'move_id': self.id}, model_name='account.move',
            name=_("Refund #%(number)s in Magento (%(move)s)", number=order.mag_order_number, move=self.name),
            dedupe_key=f'refund:{self.id}', max_attempts=3)

    def action_mag_refund(self):
        """ Make the credit memo of this credit note in Magento. """
        for move in self:
            if move.move_type != 'out_refund' or move.state != 'posted':
                raise UserError(_("Only a posted credit note is refunded in Magento."))
            if move.mag_creditmemo_id:
                raise UserError(_("%(move)s is already a credit memo of Magento.", move=move.name))
            if not move.mag_order_id:
                raise UserError(_("%(move)s is not the credit note of a Magento order.", move=move.name))
            move._mag_enqueue_refund()
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': _("The refund is being sent to Magento."), 'type': 'info'}}

    @api.model
    def _connector_job_mag_refund(self, job):
        move = self.browse(job.payload['move_id']).exists()
        if not move or move.mag_creditmemo_id:
            return _("Nothing to refund")
        return move._mag_refund(job.backend)

    def _mag_refund_values(self, store):
        """ The items, shipping and adjustment of the credit memo of this credit note. """
        self.ensure_one()
        quantities = defaultdict(float)
        shipping = adjustment = 0.0
        for line in self.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            sale_line = line.sale_line_ids[:1]
            amount = line.price_total if store.tax_included else line.price_subtotal
            if sale_line.is_delivery:
                shipping += amount
            elif sale_line.mag_line_id:
                quantities[sale_line.mag_line_id] += line.quantity
            else:
                adjustment += line.price_total
        items = [{'order_item_id': int(item_id), 'qty': qty} for item_id, qty in quantities.items() if qty > 0]
        arguments = {'shipping_amount': round(shipping, 2)}
        if adjustment > 0:
            arguments['adjustment_positive'] = round(adjustment, 2)
        elif adjustment < 0:
            arguments['adjustment_negative'] = round(-adjustment, 2)
        if store.refund_return_stock and items:
            arguments['extension_attributes'] = {'return_to_stock_items': [i['order_item_id'] for i in items]}
        return {'items': items, 'notify': store.refund_notify, 'arguments': arguments}

    def _mag_refund(self, store):
        """ The credit memo of this credit note in Magento: offline on the order, or online on the
        invoice of Magento (the money goes back through the payment method). """
        self.ensure_one()
        order = self.mag_order_id
        body = self._mag_refund_values(store)
        if store.refund_online:
            invoices = list(store._mag_search('invoices', [('order_id', order.mag_order_id, 'eq')],
                                              fields='entity_id,order_id'))
            if not invoices:
                raise UserError(_("Order #%(number)s has no invoice in Magento: it cannot be refunded online.",
                                  number=order.mag_order_number))
            memo_id = store._mag_post(f"invoice/{invoices[0]['entity_id']}/refund", dict(body, isOnline=True))
        else:
            memo_id = store._mag_post(f'order/{order.mag_order_id}/refund', body)
        memo_id = str(memo_id or '')
        self.write({'mag_creditmemo_id': memo_id, 'mag_store_id': store.id})
        if memo_id:
            # the next sync of the order finds this credit memo already applied
            order.mag_creditmemo_ids = '\n'.join(filter(None, [order.mag_creditmemo_ids, memo_id]))
        order.message_post(body=_("Refunded in Magento: credit memo %(memo)s for %(move)s.", memo=memo_id,
                                  move=self._get_html_link()))
        return self

    @api.model
    def _connector_job_mag_invoice(self, job):
        """ The invoice of a Magento order not invoiced there, offline (no payment captured). """
        move = self.browse(job.payload['move_id']).exists()
        order = self.env['sale.order'].browse(job.payload['order_id']).exists()
        if not move or not order or order.mag_invoiced:
            return _("Nothing to invoice")
        store = job.backend
        data = store._mag_get(f'orders/{order.mag_order_id}') or {}
        if order._mag_invoiced(data):
            order.mag_invoiced = True
            return _("Already invoiced in Magento")
        invoice_id = store._mag_post(f'order/{order.mag_order_id}/invoice', {'capture': False, 'notify': False})
        move.write({'mag_invoice_id': str(invoice_id or ''), 'mag_store_id': store.id})
        order.mag_invoiced = True
        return move
