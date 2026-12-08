import logging
from collections import defaultdict

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.fields import Domain
from odoo.tools import float_round

_logger = logging.getLogger(__name__)


def _float(value):
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    mag_store_id = fields.Many2one('om.magento.store', string='Magento Store', readonly=True, index=True, copy=False)
    mag_order_id = fields.Char(string='Magento ID', readonly=True, copy=False)
    mag_order_number = fields.Char(string='Magento Order', readonly=True, copy=False)
    mag_status = fields.Char(string='Magento Status', readonly=True, copy=False)
    mag_state = fields.Char(string='Magento State', readonly=True, copy=False)
    mag_paid = fields.Boolean(string='Paid in Magento', readonly=True, copy=False)
    mag_invoiced = fields.Boolean(string='Invoiced in Magento', readonly=True, copy=False)
    mag_payment_id = fields.Many2one('om.magento.payment', string='Magento Payment Method', readonly=True, copy=False)
    mag_workflow_id = fields.Many2one('om.connector.order.workflow', string='Magento Workflow', readonly=True,
                                      copy=False)
    mag_storeview_id = fields.Many2one('om.magento.storeview', string='Store View', readonly=True, copy=False)
    mag_cancelled = fields.Boolean(string='Cancelled in Magento', readonly=True, copy=False)
    mag_creditmemo_ids = fields.Text(string='Magento Credit Memos Applied', readonly=True, copy=False,
                                     help="The Magento credit memos already applied to this order, one per line.")
    mag_comment_keys = fields.Text(string='Magento Comments Imported', readonly=True, copy=False,
                                   help="The Magento comments already imported as notes, one per line.")

    _mag_order_unique = models.UniqueIndex(
        '(mag_store_id, mag_order_id) WHERE mag_order_id IS NOT NULL',
        "A Magento order is imported once per store.")

    @api.model
    def _connector_shop_order_domain(self):
        return Domain.OR([super()._connector_shop_order_domain(), [('mag_store_id', '!=', False)]])

    def action_open_in_magento(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'target': 'new', 'url': self.mag_store_id.base_url}

    def action_mag_sync(self):
        for order in self.filtered('mag_store_id'):
            self._mag_sync_order(order.mag_store_id, order.mag_order_id)

    def _connector_backend(self):
        return self.mag_store_id or super()._connector_backend()

    def _connector_retry_workflow(self):
        if not self.mag_store_id:
            return super()._connector_retry_workflow()
        self.action_mag_sync()

    def _action_cancel(self):
        """ A Magento order cancelled in Odoo is cancelled in Magento, unless Magento cancelled it. """
        to_push = self.filtered(lambda o: o.mag_store_id.cancel_push and o.mag_order_id and not o.mag_cancelled
                                and o.state != 'cancel') if not self.env.context.get('om_magento_no_cancel') \
            else self.browse()
        res = super()._action_cancel()
        for order in to_push:
            order.mag_store_id._connector_enqueue(
                '_connector_job_mag_cancel', {'order_id': order.id}, model_name='sale.order',
                name=_("Cancel #%(number)s in Magento", number=order.mag_order_number),
                dedupe_key=f'cancel:{order.id}', max_attempts=3)
        return res

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------

    @api.model
    def _connector_job_mag_import_order(self, job):
        return self._mag_sync_order(job.backend, job.payload['id'])

    @api.model
    def _connector_job_mag_cancel(self, job):
        order = self.browse(job.payload['order_id']).exists()
        if not order or not order.mag_order_id:
            return _("Nothing to cancel")
        return order._mag_cancel_in_magento()

    def _mag_cancel_in_magento(self):
        self.ensure_one()
        store = self.mag_store_id
        done = store._mag_post(f'orders/{self.mag_order_id}/cancel')
        if done is True:
            self.write({'mag_cancelled': True, 'mag_state': 'canceled', 'mag_status': 'canceled'})
            self.message_post(body=_("Cancelled in Magento."))
            return self
        self.message_post(body=_("Magento did not cancel this order: an order invoiced or shipped in Magento is "
                                 "refunded there by a credit memo instead."))
        return _("Magento refused to cancel #%(number)s", number=self.mag_order_number)

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------

    @api.model
    def _mag_sync_order(self, store, mag_id, data=None):
        """ Import the Magento order ``mag_id``, or apply its news (paid, complete, refunded, canceled)
        to the sale order imported before. Gives the sale order, or a text when skipped. """
        data = store._connector_receive('order', mag_id, lambda: store._mag_get(f'orders/{mag_id}'),
                                        reference=lambda d: d.get('increment_id'), data=data or None)
        if not data:
            return _("Order %(id)s does not exist anymore", id=mag_id)
        order = self.search([('mag_store_id', '=', store.id), ('mag_order_id', '=', str(data['entity_id']))], limit=1)
        if order:
            order = order._mag_update(data)
            order._mag_import_comments(data)
            return order
        if data.get('status') not in store.order_status_ids.mapped('code'):
            return _("#%(number)s is %(status)s: not imported", number=data.get('increment_id'),
                     status=data.get('status'))
        order = self._mag_create(store, data)
        order._mag_process(data)
        order._mag_import_comments(data)
        return order

    @api.model
    def _mag_paid(self, data):
        """ Magento paid the order: what it charged covers the total (a free order is paid). """
        total = _float(data.get('grand_total'))
        if data.get('state') in ('canceled', 'pending_payment', 'payment_review'):
            return False
        return _float(data.get('total_paid')) >= total - 0.005

    @api.model
    def _mag_invoiced(self, data):
        return _float(data.get('total_invoiced')) >= _float(data.get('grand_total')) - 0.005 \
            and bool(data.get('total_invoiced'))

    @api.model
    def _mag_shipping_data(self, data):
        """ ``(method, address)`` of the shipping of an order. """
        assignments = (data.get('extension_attributes') or {}).get('shipping_assignments') or []
        shipping = (assignments[:1] or [{}])[0].get('shipping') or {}
        return shipping.get('method') or data.get('shipping_method'), shipping.get('address')

    @api.model
    def _mag_payment_title(self, payment):
        info = payment.get('additional_information') or []
        return info[0] if info and isinstance(info[0], str) else None

    @api.model
    def _mag_rule_values(self, store, data, payment, shipping_method):
        """ ``(workflow, warehouse)`` of an order, from the rules, the payment method and the store. """
        workflow = warehouse = None
        for rule in store.order_rule_ids:
            if rule._matches(data, payment, shipping_method):
                workflow = workflow or rule.workflow_id or None
                warehouse = warehouse or rule.warehouse_id or None
        return workflow or payment.workflow_id or store.workflow_id, warehouse or store.warehouse_id

    @api.model
    def _mag_create(self, store, data):
        partner, invoice, delivery = self.env['om.magento.customer']._mag_partner(store, data)
        payment_data = data.get('payment') or {}
        payment = self.env['om.magento.payment']._mag_get(store, payment_data.get('method'),
                                                          self._mag_payment_title(payment_data))
        method, _address = self._mag_shipping_data(data)
        workflow, warehouse = self._mag_rule_values(store, data, payment, method)
        number = str(data.get('increment_id') or data['entity_id'])
        storeview = self.env['om.magento.storeview'].search(
            [('store_id', '=', store.id), ('external_id', '=', str(data.get('store_id')))], limit=1)
        vals = {
            'partner_id': partner.id,
            'partner_invoice_id': invoice.id,
            'partner_shipping_id': delivery.id,
            'company_id': store.company_id.id,
            'warehouse_id': warehouse.id,
            'date_order': store._mag_parse_date(data.get('created_at')) or fields.Datetime.now(),
            'client_order_ref': f'#{number}',
            'origin': f'#{number}',
            'mag_store_id': store.id,
            'mag_order_id': str(data['entity_id']),
            'mag_order_number': number,
            'mag_status': data.get('status'),
            'mag_state': data.get('state'),
            'mag_paid': self._mag_paid(data),
            'mag_invoiced': self._mag_invoiced(data),
            'mag_payment_id': payment.id,
            'mag_workflow_id': workflow.id,
            'mag_storeview_id': storeview.id,
            'team_id': store.team_id.id or False,
            'user_id': store.user_id.id or False,
        }
        if store.order_use_magento_number:
            vals['name'] = f"{store.order_prefix or ''}{number}"
        if pricelist := store._mag_pricelist(data.get('order_currency_code')):
            vals['pricelist_id'] = pricelist.id
        if fiscal_position := store._connector_origin_fiscal_position(warehouse, delivery, partner=invoice):
            vals['fiscal_position_id'] = fiscal_position.id
        shipping = self.env['om.magento.shipping']._mag_get(store, method, data.get('shipping_description')) \
            if method else None
        if shipping and shipping.carrier_id:
            vals['carrier_id'] = shipping.carrier_id.id
        if data.get('coupon_code') and (tags := self._connector_tags([f"coupon:{data['coupon_code'].lower()}"])):
            vals['tag_ids'] = [fields.Command.set(tags.ids)]
        order = self.with_company(store.company_id).create(vals)
        order._connector_add_lines(self._mag_line_vals(store, data, shipping), store.discount_product_id)
        order._connector_check_total(_float(data.get('grand_total')), _("Magento"))
        store._mag_apply_fields('order', order, data)
        return order

    @api.model
    def _mag_line_taxes(self, store, percent, included):
        if store.tax_mode != 'magento':
            return None
        rates = [(percent, _("Tax"))] if percent else []
        return [fields.Command.set(store._mag_taxes(rates, included).ids)]

    @api.model
    def _mag_line_vals(self, store, data, shipping=None):
        """ The lines of the sale order of ``data``: the items and the shipping, at their full price, with
        the discount of Magento on each (``connector_discount``, a line of its own, see
        ``sale.order._connector_add_lines``). A configurable item comes with a child item, the variant
        ordered: the line is the variant, at the price of the parent. """
        included = store.tax_included
        children = defaultdict(list)
        for item in data.get('items') or []:
            if item.get('parent_item_id'):
                children[item['parent_item_id']].append(item)
        lines, percents = [], set()
        for item in data.get('items') or []:
            if item.get('parent_item_id'):
                continue
            kids = children.get(item.get('item_id')) or []
            if item.get('product_type') == 'bundle':
                lines += self._mag_bundle_vals(store, item, kids, included)
                percents |= {_float(i.get('tax_percent')) for i in [item, *kids]}
                continue
            vals = self._mag_item_vals(store, item, kids[0] if kids else None, included)
            if vals:
                lines.append(vals)
                percents.add(_float(item.get('tax_percent')))
        amount = _float(data.get('shipping_incl_tax') if included else data.get('shipping_amount'))
        if amount or data.get('shipping_description'):
            product = (shipping.carrier_id.product_id if shipping else False) or store.shipping_product_id
            rate = self._mag_shipping_rate(data, percents)
            vals = {
                'product_id': product.id,
                'name': data.get('shipping_description') or product.name,
                'product_uom_qty': 1,
                'price_unit': amount,
                'is_delivery': True,
                'connector_discount': self._mag_discount(
                    _float(data.get('shipping_discount_amount')),
                    _float(data.get('shipping_discount_tax_compensation_amount')), rate, included),
            }
            if taxes := self._mag_line_taxes(store, rate, included):
                vals['tax_ids'] = taxes
            lines.append(vals)
        return lines

    @api.model
    def _mag_shipping_rate(self, data, percents):
        """ The tax rate of the shipping: Magento gives its amount only; a rate of the items when it
        is one of them. """
        base = _float(data.get('shipping_amount')) - _float(data.get('shipping_discount_amount'))
        tax = _float(data.get('shipping_tax_amount'))
        if not tax or base <= 0:
            return 0.0
        rate = tax / base * 100.0
        close = [p for p in percents if p and abs(p - rate) < 0.1]
        return close[0] if close else float_round(rate, precision_digits=2)

    @api.model
    def _mag_discount(self, amount, compensation, percent, included):
        """ The discount ``amount`` of Magento (``discount_amount`` of an item or of the shipping), taxes
        included when ``included`` (the prices of the store include taxes), else without taxes. Magento
        gives the discount with taxes and the tax in it apart (``discount_tax_compensation_amount``) when
        it applies the discounts on prices with taxes, else the discount without taxes. """
        if not amount:
            return 0.0
        if included:
            if compensation or not percent:
                return amount
            return float_round(amount * (1 + percent / 100.0), precision_digits=2)
        return amount - compensation

    @api.model
    def _mag_item_discount(self, item, included):
        """ The discount of Magento on ``item`` (an item of an order or of a credit memo), taxes included
        or not as the prices of the store. With taxes, when the row total of the item is its full price
        (some versions give it discounted), the discount is what the item costs less what Magento adds up
        for it (row total, tax and tax compensation, less the discount), so that it ends on the cent
        Magento charged. """
        amount = _float(item.get('discount_amount'))
        compensation = _float(item.get('discount_tax_compensation_amount'))
        if not amount:
            return 0.0
        quantity = _float(item.get('qty_ordered') or item.get('qty'))
        row = _float(item.get('row_total'))
        if included and quantity and row and abs(row - _float(item.get('price')) * quantity) <= 0.01 * quantity:
            paid = row + _float(item.get('tax_amount')) + compensation - amount
            return float_round(_float(item.get('price_incl_tax')) * quantity - paid, precision_digits=2)
        return self._mag_discount(amount, compensation, _float(item.get('tax_percent')), included)

    @api.model
    def _mag_item_vals(self, store, item, child, included):
        """ The line of an item at its full price (the unit price of Magento), its discount apart
        (``connector_discount``). """
        quantity = _float(item.get('qty_ordered'))
        if quantity <= 0:
            return None
        price = _float(item.get('price_incl_tax') if included else item.get('price'))
        product = self._mag_line_product(store, item, child)
        vals = {
            'product_id': product.id,
            'name': item.get('name') or product.display_name,
            'product_uom_qty': quantity,
            'price_unit': price,
            'connector_discount': self._mag_item_discount(item, included),
            'mag_line_id': str(item.get('item_id')),
        }
        if taxes := self._mag_line_taxes(store, _float(item.get('tax_percent')), included):
            vals['tax_ids'] = taxes
        return vals

    @api.model
    def _mag_bundle_vals(self, store, item, kids, included):
        """ The lines of a bundle item: the bundle, then each of its products, delivered on its own line.
        A bundle of fixed price is paid on its own line, its products at 0; a bundle of dynamic price is
        paid on the lines of its products. """
        dynamic = any(_float(kid.get('row_total')) for kid in kids)
        lines = []
        head = self._mag_item_vals(store, item, None, included)
        if head:
            if dynamic:
                head.update(price_unit=0.0, connector_discount=0.0)
            lines.append(head)
        for kid in kids:
            vals = self._mag_item_vals(store, kid, None, included)
            if not vals:
                continue
            if not dynamic:
                vals.update(price_unit=0.0, connector_discount=0.0)
            vals['name'] = f"{item.get('name') or ''}: {vals['name']}"
            lines.append(vals)
        return lines

    @api.model
    def _mag_line_product(self, store, item, child=None):
        """ The Odoo product of an order item: the linked variant, imported when it is not yet, else
        the product with its SKU, else the product of unknown items. """
        Variant = self.env['om.magento.product']
        ordered = child or item
        sku = ordered.get('sku') or item.get('sku')
        binding = Variant._connector_find(store, ordered.get('product_id')).filtered('active') \
            if ordered.get('product_id') else Variant
        if binding:
            return binding.product_id
        if match := Variant._mag_match(store, sku):
            return match
        Template = self.env['om.magento.product.template']
        if item.get('product_type') in ('configurable', 'bundle') and item.get('product_id'):
            parents = list(store._mag_search('products', [('entity_id', item['product_id'], 'eq')], fields='sku'))
            if parents:
                Template._mag_import_product(store, parents[0]['sku'])
        elif sku:
            Template._mag_import_product(store, sku, force=True)
        binding = Variant._connector_find(store, ordered.get('product_id')) if ordered.get('product_id') else Variant
        product = binding.product_id[:1] or Variant._mag_match(store, sku)
        if not product:
            self.env['om.connector.mismatch']._connector_add(store, 'product', _(
                "%(item)s is not a product known in Odoo: the order line has the product of unknown items.",
                item=ordered.get('name') or item.get('name') or sku), sku=sku or False)
        return product or store.custom_product_id

    # ------------------------------------------------------------------
    # Workflow, payments, deliveries
    # ------------------------------------------------------------------

    def _mag_workflow(self):
        self.ensure_one()
        return self.mag_workflow_id or self.mag_payment_id.workflow_id or self.mag_store_id.workflow_id

    def _mag_journal(self, workflow):
        self.ensure_one()
        return self.mag_payment_id.workflow_id.journal_id or workflow.journal_id

    def _mag_process(self, data):
        """ Run the workflow, register the payment, deliver a complete order, import the credit memos. A
        step that fails is noted on the order, the order is kept (``_connector_workflow_step``). """
        self.ensure_one()
        if self.state == 'cancel':
            return
        workflow = self._mag_workflow()
        if not workflow:
            return
        self._connector_workflow_start()
        date_order = self.date_order
        complete = data.get('state') == 'complete' and self.mag_store_id.order_deliver_complete
        if not self.invoice_ids.filtered(lambda m: m.move_type == 'out_refund' and m.state == 'posted'):
            # after a credit note, what it credits is not invoiced again
            workflow._connector_process(self, paid=False, shipped=complete)
        if self.date_order != date_order:
            # confirming dates the order of today: it keeps the date of Magento
            self.date_order = date_order
        if self.mag_paid and workflow.register_payment:
            self._connector_workflow_step(_("Register the payment"), workflow._connector_register_payment, self,
                                          journal=self._mag_journal(workflow))
        if self.state == 'sale' and complete:
            self._connector_workflow_step(_("Deliver the order"), self._mag_deliver)
        self._connector_workflow_finish()
        if _float(data.get('total_refunded')) > 0:
            self._mag_import_creditmemos()

    def _mag_deliver(self):
        """ The order was complete in Magento before it reached Odoo: its deliveries are done. """
        self.ensure_one()
        if self._connector_deliver({'om_magento_no_ship': True}):
            self._mag_invoice_delivered()

    def _mag_invoice_delivered(self):
        """ After a delivery: invoice the products invoiced on delivered quantities, and register their
        payment when the order is paid. Never for a linked order (update only). """
        for order in self.filtered(lambda o: o.state == 'sale' and not o.connector_update_only):
            workflow = order._mag_workflow()
            if workflow:
                order._connector_invoice_delivered(workflow, paid=order.mag_paid, journal=order._mag_journal(workflow))

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------

    def _mag_update(self, data):
        """ Apply the news of a Magento order to the sale order imported before. """
        self.ensure_one()
        self.write({'mag_status': data.get('status'), 'mag_state': data.get('state'),
                    'mag_paid': self._mag_paid(data) or self.mag_paid,
                    'mag_invoiced': self._mag_invoiced(data) or self.mag_invoiced})
        if data.get('state') == 'canceled':
            if self.state != 'cancel':
                self._mag_cancel()
            return self
        if self.state == 'cancel':
            return self
        self._mag_process(data)
        if data.get('state') == 'closed':
            self._mag_close()
        return self

    def _mag_close(self):
        """ The order is closed in Magento (refunded): each line keeps what was delivered or invoiced
        (net of the credit notes) and the order is locked, so that it is not to invoice anymore. Its
        invoices and credit notes are left as they are. Never for a linked order (update only). """
        self.ensure_one()
        if self.state != 'sale' or self.locked or self.connector_update_only:
            return
        quantities = {}
        for line in self.order_line.filtered(lambda l: not l.display_type and l.product_id):
            new_qty = max(line.qty_delivered, line.qty_invoiced)
            if line.product_uom_id.compare(new_qty, line.product_uom_qty) < 0:
                quantities[line] = new_qty
        self._mag_set_quantities(quantities, _("order closed in Magento"))
        self.action_lock()
        self.message_post(body=_("Locked: the order is closed in Magento."))

    def _mag_cancel(self):
        """ The order was canceled in Magento. """
        self.ensure_one()
        self.mag_cancelled = True
        delivered = self.picking_ids.filtered(lambda p: p.state == 'done')
        posted = self.invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
        if posted and self.connector_update_only:
            self.message_post(body=_(
                "This order was canceled in Magento. It is a linked order with a posted invoice: its invoice is left "
                "as it is; cancel the order or credit the invoice by hand if needed."))
            return
        if delivered or posted.filtered(lambda m: m.payment_state != 'not_paid'):
            self.message_post(body=_(
                "This order was canceled in Magento, but it is already delivered or paid in Odoo: its credit memos are "
                "imported as credit notes; return the goods by hand."))
            return
        posted.button_draft()
        self.invoice_ids.filtered(lambda m: m.state == 'draft').button_cancel()
        self.with_context(disable_cancel_warning=True, om_magento_no_cancel=True).action_cancel()
        self.message_post(body=_("Canceled in Magento."))

    # ------------------------------------------------------------------
    # Comments of Magento
    # ------------------------------------------------------------------

    def _mag_import_comments(self, data):
        """ The comments of the Magento order (its status history), of its invoices and of its credit
        memos not imported yet, as internal notes: on the invoice or credit note linked to the Magento
        invoice or credit memo, else on the order. When the store imports the comments. """
        self.ensure_one()
        store = self.mag_store_id
        if not store.comment_import:
            return
        known = set((self.mag_comment_keys or '').split())
        found = []  # (key, record, title, comment)
        for history in data.get('status_histories') or []:
            found.append((f"order:{history.get('entity_id') or history.get('created_at')}", self,
                          _("Magento order comment"), history))
        Move = self.env['account.move']
        for path, field, title, prefix, amount in (
                ('invoices', 'mag_invoice_id', _("Magento invoice comment"), 'invoice', 'total_invoiced'),
                ('creditmemos', 'mag_creditmemo_id', _("Magento credit memo comment"), 'creditmemo', 'total_refunded')):
            if _float(data.get(amount)) <= 0:
                continue
            for record in store._mag_search(path, [('order_id', self.mag_order_id, 'eq')]):
                comments = record.get('comments') or []
                if not comments:
                    continue
                move = Move.search([('mag_store_id', '=', store.id), (field, '=', str(record.get('entity_id')))],
                                   limit=1)
                for comment in comments:
                    found.append((f"{prefix}:{comment.get('entity_id') or comment.get('created_at')}", move or self,
                                  f"{title} {record.get('increment_id') or record.get('entity_id')}", comment))
        new_keys = []
        for key, record, title, comment in sorted(found, key=lambda f: (str(f[3].get('created_at') or ''), f[0])):
            text = (comment.get('comment') or '').strip()
            if key in known or not text:
                continue
            details = [_("%(date)s (UTC)", date=comment.get('created_at'))] if comment.get('created_at') else []
            if comment.get('status'):
                details.append(_("status %(status)s", status=comment['status']))
            if comment.get('is_customer_notified'):
                details.append(_("customer notified"))
            if comment.get('is_visible_on_front'):
                details.append(_("visible to the customer"))
            body = Markup("<p><b>%s</b> %s</p><p>%s</p>") % (
                title, ', '.join(details), Markup('<br/>').join(text.splitlines()))
            record.message_post(body=body, subtype_xmlid='mail.mt_note', message_type='comment')
            known.add(key)
            new_keys.append(key)
        if new_keys:
            self.mag_comment_keys = '\n'.join(filter(None, [self.mag_comment_keys, *new_keys]))

    # ------------------------------------------------------------------
    # Credit memos of Magento
    # ------------------------------------------------------------------

    def _mag_import_creditmemos(self):
        """ A credit note for each credit memo of Magento not imported yet, paid back in the journal of
        the payment method; and a return of the refunded products, when asked. """
        self.ensure_one()
        store = self.mag_store_id
        if not store.refund_import:
            return
        known = set((self.mag_creditmemo_ids or '').split())
        known |= set(self.env['account.move'].search([('mag_store_id', '=', store.id),
                                                      ('mag_creditmemo_id', '!=', False)]).mapped('mag_creditmemo_id'))
        for memo in store._mag_search('creditmemos', [('order_id', self.mag_order_id, 'eq')]):
            memo_id = str(memo.get('entity_id'))
            if memo_id in known:
                continue
            if self.connector_update_only:
                # a linked order: its refunds may be in Odoo already, nothing is credited nor returned
                self.message_post(body=_(
                    "Magento credit memo %(number)s (%(amount)s) is not imported: this order is a linked order "
                    "(update only). Credit it by hand if needed.",
                    number=memo.get('increment_id') or memo_id,
                    amount=self.currency_id.format(abs(_float(memo.get('grand_total'))))))
                known.add(memo_id)
                self.mag_creditmemo_ids = '\n'.join(filter(None, [self.mag_creditmemo_ids, memo_id]))
                continue
            quantities = self._mag_refunded_quantities(memo)
            self._mag_credit_note(memo, quantities)
            self._mag_reduce_refunded(quantities, _("Magento credit memo %(number)s",
                                                    number=memo.get('increment_id') or memo_id))
            if store.refund_create_return:
                self._connector_return({line: qty for line, qty in quantities.items() if not line.is_delivery},
                                       validate=store.refund_validate_return, context={'om_magento_no_ship': True})
            known.add(memo_id)
            self.mag_creditmemo_ids = '\n'.join(filter(None, [self.mag_creditmemo_ids, memo_id]))

    def _mag_refunded_quantities(self, memo):
        """ ``{sale order line: quantity}`` refunded by the credit memo ``memo``. The child items of the
        configurable items are left out: their parent is the line. """
        self.ensure_one()
        lines_by_id = {line.mag_line_id: line for line in self.order_line if line.mag_line_id}
        quantities = defaultdict(float)
        for item in memo.get('items') or []:
            line = lines_by_id.get(str(item.get('order_item_id')))
            if line and _float(item.get('qty')):
                quantities[line] += _float(item.get('qty'))
        return quantities

    def _mag_credit_note(self, memo, quantities):
        """ The credit note of the credit memo ``memo``, with the amounts of the memo when it gives them:
        each item at its price with its discount on a line of the Discount Product, the shipping, the fee
        kept (``adjustment_negative``) and the adjustment (``adjustment_positive``) on lines without taxes,
        its taxes and total checked against those of the memo. On the invoice of the memo, else on the
        one that still has the refunded quantities. Posted as the store says. """
        self.ensure_one()
        store = self.mag_store_id
        total = abs(_float(memo.get('grand_total')))
        if not total:
            return self.env['account.move']
        if not self.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted'):
            self.message_post(body=_("Magento refunded %(amount)s before this order was invoiced: the refunded "
                                     "quantities leave the order, no credit note is needed.",
                                     amount=self.currency_id.format(total)))
            return self.env['account.move']
        included = store.tax_included
        shipping = _float(memo.get('shipping_incl_tax') if included else memo.get('shipping_amount'))
        items = {str(item.get('order_item_id')): item for item in memo.get('items') or []}
        # a memo with the amounts of its items: the credit note has them, its total is checked
        detailed = any('price' in item or 'price_incl_tax' in item for item in items.values())
        lines = []
        for line, quantity in quantities.items():
            item = items.get(line.mag_line_id) or {}
            options = {}
            if detailed and ('price' in item or 'price_incl_tax' in item):
                if line.price_unit:
                    options['price_unit'] = _float(item.get('price_incl_tax') if included else item.get('price'))
                    options['discount'] = self._mag_item_discount(item, included)
                else:
                    # a bundle paid on another line
                    options['price_unit'] = 0.0
            lines.append((line, quantity, options))
        invoice = self.env['account.move']
        if memo.get('invoice_id'):
            invoice = invoice.search([('mag_store_id', '=', store.id), ('mag_invoice_id', '=', str(memo['invoice_id'])),
                                      ('move_type', '=', 'out_invoice'), ('state', '=', 'posted')], limit=1)
        extra_lines = []
        if detailed or memo.get('adjustment_positive') or memo.get('adjustment_negative'):
            extra_lines = [(_("Refund adjustment"), abs(_float(memo.get('adjustment_positive')))),
                           (_("Retained fee"), -abs(_float(memo.get('adjustment_negative'))))]
        credit_note = self._connector_credit_note(
            lines, total,
            _("Magento credit memo %(number)s", number=memo.get('increment_id') or memo.get('entity_id')),
            shipping=shipping, shipping_product=store.shipping_product_id,
            adjustment_product=store.refund_adjustment_product_id, discount_product=store.discount_product_id,
            invoice=invoice, extra_lines=extra_lines,
            tax_total=abs(_float(memo.get('tax_amount'))) if detailed and 'tax_amount' in memo else None,
            adjust=not detailed, post=store.refund_post,
            extra_vals={'mag_store_id': store.id, 'mag_creditmemo_id': str(memo['entity_id'])})
        workflow = self._mag_workflow()
        if credit_note and workflow and workflow.register_payment and self.mag_paid:
            workflow._connector_refund_payment(credit_note, amount=total, journal=self._mag_journal(workflow))
        self.message_post(body=_("Credit memo of Magento imported: %(move)s.", move=credit_note._get_html_link()))
        return credit_note

    def _mag_reduce_refunded(self, quantities, reason):
        """ The refunded lines lose the refunded quantity (never less than delivered), so that the order
        is not invoiced again for what was refunded: for the credit memos of Magento and the credit notes
        of Odoo sent to Magento. ``reason``: written in the chatter. """
        self.ensure_one()
        changes = {}
        for line, quantity in quantities.items():
            if line.is_delivery or quantity <= 0:
                continue
            new_qty = max(line.product_uom_qty - quantity, line.qty_delivered)
            if new_qty < line.product_uom_qty:
                changes[line] = new_qty
        self._mag_set_quantities(changes, reason)

    def _mag_set_quantities(self, quantities, reason):
        """ Set the ordered quantities ``{sale order line: quantity}``, each change written in the chatter
        with ``reason``; their prices and discounts are kept. A locked order is left as it is. """
        self.ensure_one()
        if not quantities:
            return
        if self.locked:
            self.message_post(body=_("The ordered quantities are not changed (%(reason)s): the order is locked.",
                                     reason=reason))
            return
        changes = []
        for line, new_qty in quantities.items():
            changes.append(_("%(product)s: ordered %(old)s → %(new)s", product=line.name,
                             old=line.product_uom_qty, new=new_qty))
            line.write({'product_uom_qty': new_qty, 'price_unit': line.price_unit, 'discount': line.discount})
        self.message_post(body=Markup('<p>%s</p><ul>%s</ul>') % (
            _("Ordered quantities changed: %(reason)s", reason=reason),
            Markup().join(Markup('<li>%s</li>') % change for change in changes)))


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    mag_line_id = fields.Char(string='Magento Item ID', readonly=True, copy=False)
