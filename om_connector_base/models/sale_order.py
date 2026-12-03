import logging

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import float_round

_logger = logging.getLogger(__name__)

# the failures of the workflow steps of the orders being processed (``_connector_workflow_start``)
WORKFLOW_BUFFER = 'om_connector_workflow_runs'


class SaleOrder(models.Model):
    """ Helpers shared by the connectors for the orders they import. """
    _inherit = 'sale.order'

    connector_update_only = fields.Boolean(
        string='Linked Order (Update Only)', readonly=True, copy=False,
        help="This order was already in Odoo and was linked to its order in the shop by Link Existing Records. The "
             "connector updates its status and notes and cancels it when the shop cancels it, but never confirms "
             "it, creates, posts, resets or pays its invoices, imports its refunds as credit notes or returns, or "
             "validates its deliveries: that stays in your hands.")
    connector_workflow_error = fields.Text(
        string='Workflow Problem', readonly=True, copy=False,
        help="A step of the workflow of this imported order failed (e.g. its invoice or payment in a period "
             "locked in Accounting): the order is kept as the steps before left it. Fix the problem, then click "
             "Run the Workflow Again.")

    @api.model
    def _connector_shop_order_domain(self):
        """ The domain of the orders imported by the connectors (their KPIs in the digest): each
        connector adds its own orders. """
        return Domain.FALSE

    @api.model
    def _connector_discount(self, amount, discount_amount):
        """ The discount percentage of ``discount_amount`` on ``amount``. """
        if not amount or not discount_amount:
            return 0.0
        return float_round(discount_amount / amount * 100.0, precision_digits=6)

    def _connector_backend(self):
        """ The connection (store) the order was imported from, or None: each connector gives its own. """
        self.ensure_one()
        return None

    def _connector_retry_workflow(self):
        """ Run the workflow of the imported order again (Run the Workflow Again): each connector reads
        the order from its shop again and applies it. """
        raise UserError(_("This order was not imported from a shop."))

    def action_connector_retry_workflow(self):
        """ Run the workflow again (the button of an order whose workflow stopped): as the job of its import
        would, once the user is checked to be a connector user. """
        if not self.env.su and not self.env.user.has_group('om_connector_base.group_om_connector_user'):
            raise AccessError(_("Only the connector users can run the workflow of an imported order again."))
        for order in self.filtered('connector_workflow_error'):
            order.sudo().with_company(order.company_id)._connector_retry_workflow()

    def _connector_check_total(self, total, source):
        """ A note on the order when its total is not ``total``, the total of the shop: the order is
        kept, the user checks it (a rounding, a tax set up differently). The difference is also listed in
        the mismatches of the connectors. """
        self.ensure_one()
        self.env['om.connector.mismatch']._connector_link_pending(self)
        if self.currency_id.compare_amounts(self.amount_total, total) != 0:
            message = _(
                "The total of this order in Odoo (%(odoo)s) is not the total in %(source)s (%(total)s): check its "
                "taxes and discounts.",
                odoo=self.currency_id.format(self.amount_total), source=source, total=self.currency_id.format(total))
            self.message_post(body=message)
            if backend := self._connector_backend():
                self.env['om.connector.mismatch']._connector_add(backend, 'total', message, order=self)

    # ------------------------------------------------------------------
    # Workflow steps: a step that fails is noted, the order is kept
    # ------------------------------------------------------------------

    def _connector_workflow_start(self):
        """ The connector starts processing the order (workflow, payments, deliveries): the failures of
        its steps are gathered until ``_connector_workflow_finish``. """
        self.ensure_one()
        self.env.cr.cache.setdefault(WORKFLOW_BUFFER, {})[self.id] = []

    def _connector_workflow_finish(self):
        """ The connector processed the order: note the failures of its steps, or that the workflow
        runs fine again after a failure. """
        self.ensure_one()
        failures = self.env.cr.cache.setdefault(WORKFLOW_BUFFER, {}).pop(self.id, None)
        if failures:
            self._connector_workflow_report(failures)
        elif failures is not None and self.connector_workflow_error:
            self.connector_workflow_error = False
            self.message_post(body=_("The workflow of this order ran without problem."))

    def _connector_workflow_step(self, step, function, *args, **kwargs):
        """ Run ``function(*args, **kwargs)``, a step of the workflow of the order named ``step``, on its
        own: when it fails with an error of the user (a lock date, a missing account, a constraint), what
        it did is undone, the failure is noted on the order and the order is kept as it is. Gives what
        ``function`` gives, else None. Other errors (network, bugs) fail the job as before. """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                return function(*args, **kwargs)
        except (UserError, ValidationError) as error:
            _logger.info("Order %s: the step %s of its workflow failed: %s", self.id, step, error)
            message = _("%(step)s: %(error)s", step=step, error=str(error))
            runs = self.env.cr.cache.setdefault(WORKFLOW_BUFFER, {})
            if self.id in runs:
                runs[self.id].append(message)
            else:
                self._connector_workflow_report([message])
            return None

    def _connector_workflow_report(self, failures):
        """ Note the failed steps ``failures`` (texts): on the order (its Workflow Problem and a note), and
        in the mismatches of its connection. """
        self.ensure_one()
        text = '\n'.join(failures)
        self.connector_workflow_error = text
        self.message_post(body=Markup('<p>%s</p><ul>%s</ul><p>%s</p>') % (
            _("The workflow of this order stopped, the order is kept:"),
            Markup().join(Markup('<li>%s</li>') % failure for failure in failures),
            _("Fix the problem, then click Run the Workflow Again.")))
        if backend := self._connector_backend():
            Mismatch = self.env['om.connector.mismatch']
            for failure in failures:
                Mismatch._connector_add(backend, 'workflow', failure, order=self)

    def _connector_invoice_delivered(self, workflow, paid=False, journal=None):
        """ After a delivery: invoice the products invoiced on delivered quantities as ``workflow`` says
        (posted, dated on the order date when it says so), and register their payment in ``journal`` when
        ``paid``. Each step on its own (``_connector_workflow_step``). Never for a linked order (update
        only). """
        self.ensure_one()
        if self.state != 'sale' or self.connector_update_only or not workflow or not workflow.create_invoice \
                or self.invoice_status != 'to invoice':
            return self.env['account.move']
        invoices = self._connector_workflow_step(_("Invoice the delivered products"), workflow._connector_invoice,
                                                 self) or self.env['account.move']
        if invoices and workflow.post_invoice and workflow.register_payment and paid:
            self._connector_workflow_step(_("Register the payment"), workflow._connector_register_payment, self,
                                          journal=journal)
        return invoices

    def _connector_deliver(self, context=None):
        """ The order was shipped by the shop before it reached Odoo: its open deliveries are done, every
        step of them (pick, pack, ship, dropship), in the order of the chain. Receipts and returns are left.
        ``context``: added to the validation, e.g. to tell the connector not to ship it again.
        Gives the pickings validated; none for a linked order (update only). """
        self.ensure_one()
        if self.connector_update_only:
            return self.env['stock.picking']
        done = self.env['stock.picking']
        todo = self._connector_open_pickings()
        while todo:
            # a picking waiting for another one to do (ship after pick) comes after it
            ready = todo.filtered(lambda p: not (p.move_ids.move_orig_ids.picking_id & (todo - p))) or todo
            for move in ready.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                move.quantity = move.product_uom_qty
                move.picked = True
            ready.with_context(skip_backorder=True, skip_sanity_check=True, **(context or {}))._action_done()
            done |= ready
            # the next step of a delivery in several steps (pack, ship) is made when the step before is done
            todo = self._connector_open_pickings() - done
        return done

    def _connector_open_pickings(self):
        """ The open pickings of the order but its receipts and returns. """
        self.ensure_one()
        return self.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel') and p.picking_type_code != 'incoming')

    def _connector_credit_note(self, lines, total, ref, *, shipping=0.0, shipping_product=None,
                               adjustment_product=None, narration=False, extra_vals=None):
        """ A posted credit note for a refund of the shop, on the posted invoice of the order.

        :param lines: ``[(sale order line, quantity)]``: the refunded products; only what was invoiced
            is credited on its line, the rest goes in the adjustment
        :param total: the amount refunded by the shop
        :param shipping: the refunded shipping, on ``shipping_product``, taxed as the delivery line
        :param adjustment_product: what the shop refunded besides the lines and the shipping
        :param extra_vals: other values of the credit note (the refund ID of the connector…)
        Gives the credit note, or an empty recordset when the order has no posted invoice or is a
        linked order (update only). """
        self.ensure_one()
        if self.connector_update_only:
            return self.env['account.move']
        invoice = self.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted')[:1]
        if not invoice or not total:
            return self.env['account.move']
        line_vals = []
        for sale_line, quantity in lines:
            quantity = min(quantity, sale_line.qty_invoiced)
            if quantity <= 0:
                continue
            line_vals.append({
                'product_id': sale_line.product_id.id,
                'name': sale_line.name,
                'quantity': quantity,
                'price_unit': sale_line.price_unit,
                'discount': sale_line.discount,
                'tax_ids': [fields.Command.set(sale_line.tax_ids.ids)],
                'sale_line_ids': [fields.Command.link(sale_line.id)],
            })
        if shipping and shipping_product:
            delivery = self.order_line.filtered('is_delivery')[:1]
            line_vals.append({
                'product_id': shipping_product.id,
                'name': _("Shipping refund"),
                'quantity': 1,
                'price_unit': shipping,
                'tax_ids': [fields.Command.set(delivery.tax_ids.ids)] if delivery else [fields.Command.clear()],
                'sale_line_ids': [fields.Command.link(delivery.id)] if delivery else [],
            })
        credit_note = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'out_refund',
            'partner_id': self.partner_invoice_id.id,
            'invoice_origin': self.name,
            'ref': ref,
            'reversed_entry_id': invoice.id,
            'currency_id': self.currency_id.id,
            'journal_id': invoice.journal_id.id,
            'narration': narration,
            'invoice_line_ids': [fields.Command.create(vals) for vals in line_vals],
            **(extra_vals or {}),
        })
        difference = self.currency_id.round(total - credit_note.amount_total)
        if not self.currency_id.is_zero(difference) and adjustment_product:
            credit_note.invoice_line_ids = [fields.Command.create({
                'product_id': adjustment_product.id,
                'name': _("Refund adjustment"),
                'quantity': 1,
                'price_unit': difference,
                'tax_ids': [fields.Command.clear()],
            })]
        credit_note.action_post()
        return credit_note

    def _connector_return(self, quantities, validate=False, context=None):
        """ Return to stock the products of the order shipped by its done deliveries: the quantities are
        taken from the deliveries that shipped them, the oldest first, never more than a delivery shipped
        less what was returned from it already; one return per delivery.

        :param quantities: ``{sale order line: quantity}`` to return
        :param validate: validate the returns at once
        :param context: added to the validation
        Gives the returns, or None when there is nothing to return or the order is a linked order
        (update only). """
        self.ensure_one()
        if self.connector_update_only:
            return None
        left = {line: qty for line, qty in quantities.items() if qty > 0}
        deliveries = self.picking_ids.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'outgoing') \
            .sorted(lambda p: (p.date_done or p.create_date, p.id))
        if not left or not deliveries:
            return None
        returns = self.env['stock.picking']
        for delivery in deliveries:
            wanted = {}  # {move of the delivery: quantity to return}
            for move in delivery.move_ids.filtered(lambda m: m.state == 'done' and m.sale_line_id in left):
                returned = sum(m.product_uom_qty for m in move.returned_move_ids if m.state != 'cancel')
                quantity = min(left[move.sale_line_id], move.quantity - returned)
                if quantity > 0:
                    wanted[move] = quantity
                    left[move.sale_line_id] -= quantity
            if not wanted:
                continue
            returned = delivery._create_return()
            for move in returned.move_ids:
                quantity = wanted.get(move.origin_returned_move_id, 0.0)
                if quantity > 0:
                    move.product_uom_qty = quantity
                else:
                    move.unlink()
            if not returned.move_ids:
                returned.unlink()
                continue
            returns |= returned
            if not any(qty > 0 for qty in left.values()):
                break
        if not returns:
            return None
        returns.action_confirm()
        returns.action_assign()
        if validate:
            for move in returns.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            returns.with_context(skip_backorder=True, **(context or {}))._action_done()
        return returns

    @api.model
    def _connector_tags(self, names):
        """ The sales tags named ``names``, found or created. """
        Tag = self.env['crm.tag']
        tags = Tag.browse()
        for name in {n.strip() for n in names or [] if n and n.strip()}:
            tags |= Tag.search([('name', '=', name)], limit=1) or Tag.create({'name': name})
        return tags


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _prepare_procurement_values(self):
        """ An order the shop shipped already (``connector_shipped`` in the context, see the workflow) is
        delivered from the stock of its warehouse, following its delivery steps: its products are not
        bought, made or dropshipped again. """
        values = super()._prepare_procurement_values()
        if self.env.context.get('connector_shipped'):
            route = self.sudo().warehouse_id.delivery_route_id
            if route:
                values['route_ids'] = route
        return values
