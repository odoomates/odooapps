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
                    model_name='account.move',
                    name=_("Invoice #%(number)s in Magento (%(move)s)", number=order.mag_order_number, move=move.name),
                    dedupe_key=f'invoice:{move.id}', max_attempts=3)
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

    def _mag_refund_values(self, store, order_data=None):
        """ The items, shipping and adjustment of the credit memo of this credit note. Magento refunds the
        items at their price less their share of the discount, as it computes them: with the order of
        Magento (``order_data``), the adjustment is what makes the credit memo the total of this credit
        note; without it, the lines of the credit note that are not items nor shipping. """
        self.ensure_one()
        quantities = defaultdict(float)
        shipping = shipping_total = adjustment = 0.0
        for line in self.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            sale_line = line.sale_line_ids[:1]
            amount = line.price_total if store.tax_included else line.price_subtotal
            if sale_line.is_delivery:
                shipping += amount
                shipping_total += line.price_total
            elif sale_line.mag_line_id:
                quantities[sale_line.mag_line_id] += line.quantity
            else:
                adjustment += line.price_total
        items = [{'order_item_id': int(item_id), 'qty': qty} for item_id, qty in quantities.items() if qty > 0]
        order_items = {str(item.get('item_id')): item for item in (order_data or {}).get('items') or []}
        if order_items:
            expected = shipping_total + sum(
                quantities[item_id] * self._mag_unit_refund(order_items.get(item_id) or {}, store.tax_included)
                for item_id in quantities)
            adjustment = self.currency_id.round(self.amount_total - expected)
        arguments = {'shipping_amount': round(shipping, 2)}
        if self.currency_id.compare_amounts(adjustment, 0) > 0:
            arguments['adjustment_positive'] = round(adjustment, 2)
        elif self.currency_id.compare_amounts(adjustment, 0) < 0:
            arguments['adjustment_negative'] = round(-adjustment, 2)
        if store.refund_return_stock and items:
            arguments['extension_attributes'] = {'return_to_stock_items': [i['order_item_id'] for i in items]}
        return {'items': items, 'notify': store.refund_notify, 'arguments': arguments}

    @api.model
    def _mag_unit_refund(self, item, included):
        """ What Magento refunds, taxes included, for one unit of the order item ``item``: its price less
        its share of the discount. """
        quantity = float(item.get('qty_ordered') or 0.0)
        if quantity <= 0:
            return 0.0
        SaleOrder = self.env['sale.order']
        percent = float(item.get('tax_percent') or 0.0)
        if included:
            total = float(item.get('price_incl_tax') or 0.0) * quantity - SaleOrder._mag_item_discount(item, True)
        else:
            total = (float(item.get('price') or 0.0) * quantity - SaleOrder._mag_item_discount(item, False)) \
                * (1 + percent / 100.0)
        return total / quantity

    def _mag_refund(self, store):
        """ The credit memo of this credit note in Magento: offline on the order, or online on the
        invoice of Magento (the money goes back through the payment method), the one of the invoice it
        credits when it was sent to Magento. The refunded quantities leave the order; a credit memo whose
        total is not the one of this credit note is noted. """
        self.ensure_one()
        order = self.mag_order_id
        order_data = store._mag_get(f'orders/{order.mag_order_id}') or {}
        body = self._mag_refund_values(store, order_data)
        if store.refund_online:
            mag_invoice_id = self.reversed_entry_id.mag_invoice_id
            if not mag_invoice_id:
                invoices = list(store._mag_search('invoices', [('order_id', order.mag_order_id, 'eq')],
                                                  fields='entity_id,order_id'))
                if not invoices:
                    raise UserError(_("Order #%(number)s has no invoice in Magento: it cannot be refunded online.",
                                      number=order.mag_order_number))
                mag_invoice_id = invoices[0]['entity_id']
            memo_id = store._mag_post(f"invoice/{mag_invoice_id}/refund", dict(body, isOnline=True))
        else:
            memo_id = store._mag_post(f'order/{order.mag_order_id}/refund', body)
        memo_id = str(memo_id or '')
        self.write({'mag_creditmemo_id': memo_id, 'mag_store_id': store.id})
        if memo_id:
            # the next sync of the order finds this credit memo already applied
            order.mag_creditmemo_ids = '\n'.join(filter(None, [order.mag_creditmemo_ids, memo_id]))
        order.message_post(body=_("Refunded in Magento: credit memo %(memo)s for %(move)s.", memo=memo_id,
                                  move=self._get_html_link()))
        quantities = defaultdict(float)
        for line in self.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            sale_line = line.sale_line_ids[:1]
            if sale_line.mag_line_id and not sale_line.is_delivery:
                quantities[sale_line] += line.quantity
        order._mag_reduce_refunded(quantities, _("credit note %(move)s sent to Magento", move=self.name))
        if memo_id:
            memo = store._mag_get(f'creditmemo/{memo_id}') or {}
            self._mag_check_total(memo, _("credit memo"))
        return self

    def _mag_check_total(self, document, kind):
        """ Note on the order, and as a mismatch, a Magento ``document`` (an invoice or a credit memo made
        from this move) whose total is not the total of this move. """
        self.ensure_one()
        if not document or 'grand_total' not in document:
            return True
        total = abs(float(document.get('grand_total') or 0.0))
        if self.currency_id.compare_amounts(total, self.amount_total) == 0:
            return True
        order = self.mag_order_id or self.invoice_line_ids.sale_line_ids.order_id.filtered('mag_store_id')[:1]
        message = _("The Magento %(kind)s %(number)s of %(move)s is %(magento)s, not %(odoo)s: check both.",
                    kind=kind, number=document.get('increment_id') or document.get('entity_id') or '',
                    move=self.name, magento=self.currency_id.format(total),
                    odoo=self.currency_id.format(self.amount_total))
        if order:
            order.message_post(body=message)
            self.env['om.connector.mismatch']._connector_add(order.mag_store_id, 'total', message, order=order)
        return False

    @api.model
    def _connector_job_mag_invoice(self, job):
        """ The invoice in Magento of this Odoo invoice, offline (no payment captured): the items and
        quantities of its lines, never more than Magento has left to invoice. The order is invoiced in
        Magento once Magento says so; a Magento invoice whose total is not the one of this invoice is
        noted. """
        move = self.browse(job.payload['move_id']).exists()
        order = self.env['sale.order'].browse(job.payload['order_id']).exists()
        if not move or not order or order.mag_invoiced or move.mag_invoice_id:
            return _("Nothing to invoice")
        store = job.backend
        data = store._mag_get(f'orders/{order.mag_order_id}') or {}
        if order._mag_invoiced(data):
            order.mag_invoiced = True
            return _("Already invoiced in Magento")
        items = move._mag_invoice_items(order, data)
        if not items:
            return _("Already invoiced in Magento")
        invoice_id = store._mag_post(f'order/{order.mag_order_id}/invoice',
                                     {'capture': False, 'notify': False, 'items': items})
        move.write({'mag_invoice_id': str(invoice_id or ''), 'mag_store_id': store.id})
        if order._mag_invoiced(store._mag_get(f'orders/{order.mag_order_id}') or {}):
            order.mag_invoiced = True
        if invoice_id:
            move._mag_check_total(store._mag_get(f'invoices/{invoice_id}') or {}, _("invoice"))
        return move

    def _mag_invoice_items(self, order, data):
        """ ``[{order_item_id, qty}]``: the items of the Magento order ``data`` invoiced by this invoice,
        from the Magento items of its lines (a configurable item is its parent item, the one of the line;
        the products of a bundle come with the bundle), never more than Magento has left to invoice. """
        self.ensure_one()
        order_items = {str(item.get('item_id')): item for item in data.get('items') or []}
        quantities = defaultdict(float)
        for line in self.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            for sale_line in line.sale_line_ids.filtered(lambda l: l.order_id == order and l.mag_line_id):
                item = order_items.get(sale_line.mag_line_id)
                if order_items and (not item or item.get('parent_item_id')):
                    continue
                quantities[sale_line.mag_line_id] += line.quantity
        items = []
        for item_id, quantity in quantities.items():
            item = order_items.get(item_id)
            if item:
                left = float(item.get('qty_ordered') or 0.0) - float(item.get('qty_invoiced') or 0.0) \
                    - float(item.get('qty_canceled') or 0.0)
                quantity = min(quantity, left)
            if quantity > 0:
                items.append({'order_item_id': int(item_id), 'qty': quantity})
        return items
