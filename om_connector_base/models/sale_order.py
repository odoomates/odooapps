import logging
from collections import defaultdict

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import float_compare, float_round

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
    connector_total_mismatch = fields.Boolean(
        string='Total Differs from the Shop', readonly=True, copy=False,
        help="The total of this order in Odoo is not the total of the shop: its invoices are not posted "
             "automatically, they stay in draft for you to check. Fixed when the totals match again, or when the "
             "total mismatch is marked as checked.")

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
        kept, the user checks it (a rounding, a tax set up differently), and its invoices are not posted
        automatically (``connector_total_mismatch``). The difference is also listed in the mismatches of
        the connectors. Totals that match again lift the block. Gives True when the totals match. """
        self.ensure_one()
        self.env['om.connector.mismatch']._connector_link_pending(self)
        if self.currency_id.compare_amounts(self.amount_total, total) != 0:
            message = _(
                "The total of this order in Odoo (%(odoo)s) is not the total in %(source)s (%(total)s): check its "
                "taxes and discounts. Its invoices are not posted automatically until the totals match or the "
                "mismatch is marked as checked.",
                odoo=self.currency_id.format(self.amount_total), source=source, total=self.currency_id.format(total))
            self.message_post(body=message)
            self.connector_total_mismatch = True
            if backend := self._connector_backend():
                self.env['om.connector.mismatch']._connector_add(backend, 'total', message, order=self)
            return False
        if self.connector_total_mismatch:
            self.connector_total_mismatch = False
            self.message_post(body=_("The total of this order matches %(source)s again.", source=source))
        return True

    # ------------------------------------------------------------------
    # Discounts of the shop: a line of its own after the line discounted
    # ------------------------------------------------------------------

    def _connector_add_lines(self, vals_list, discount_product=None):
        """ Add the lines ``vals_list`` to the order, in this order. A line whose values have
        ``connector_discount`` (the amount of the discount the shop gave on it, taxes included or not
        as its price) is followed by its discount line (``_connector_discount_line``). Gives the lines. """
        self.ensure_one()
        Line = self.env['sale.order.line']
        lines = Line
        for vals in vals_list:
            vals = dict(vals)
            discount = vals.pop('connector_discount', 0.0)
            line = Line.create({**vals, 'order_id': self.id})
            lines |= line
            if discount and not self.currency_id.is_zero(discount):
                lines |= line._connector_discount_line(discount, discount_product)
        return lines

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
                               adjustment_product=None, narration=False, extra_vals=None, invoice=None,
                               discount_product=None, extra_lines=None, tax_total=None, adjust=True, post=True):
        """ A credit note for a refund of the shop, on the posted invoice of the order it credits.

        :param lines: ``[(sale order line, quantity)]`` or ``[(sale order line, quantity, options)]``: the
            refunded products; only what was invoiced is credited on its line. ``options``: ``price_unit``,
            the refunded price of a unit (else the price and discount of the order line), and ``discount``,
            the amount of the discount of the shop on what is refunded: a line of ``discount_product`` with
            the taxes of the order line
        :param total: the amount refunded by the shop
        :param shipping: the refunded shipping, on ``shipping_product``, taxed as the delivery line
        :param adjustment_product: what the shop refunded besides the lines and the shipping (``adjust``),
            and the lines of ``extra_lines``
        :param extra_vals: other values of the credit note (the refund ID of the connector…)
        :param invoice: the invoice credited, when the shop says it; else the posted invoice of the order
            that still has the refunded quantities to credit (``_connector_refund_invoice``)
        :param extra_lines: ``[(label, amount)]``: lines without taxes on ``adjustment_product`` (a fee kept
            by the shop is negative)
        :param tax_total: the taxes refunded by the shop, when it gives them: checked (a cent per taxed line is
            a rounding of the shop)
        :param adjust: the difference with ``total`` goes on a line of ``adjustment_product``; else it is a
            difference to check
        :param post: post the credit note (the option of the store)
        A credit note whose invoice is not certain, whose total or taxes are not those of the shop, stays in
        draft, with a note on the order and a mismatch. Gives the credit note, or an empty recordset when
        the order has no posted invoice or is a linked order (update only). """
        self.ensure_one()
        Move = self.env['account.move']
        if self.connector_update_only:
            return Move
        invoices = self.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted')
        if not invoices or not total:
            return Move
        refunded = []  # (sale line, quantity, options)
        for entry in lines:
            sale_line, quantity = entry[0], entry[1]
            options = entry[2] if len(entry) > 2 else {}
            quantity = min(quantity, sale_line.qty_invoiced)
            if quantity > 0:
                refunded.append((sale_line, quantity, options))
        problems = []
        if invoice and invoice not in invoices:
            invoice = Move
        if not invoice:
            candidates = self._connector_refund_invoices(invoices, refunded)
            if len(candidates) == 1:
                invoice = candidates
            elif candidates:
                problems.append(_("several invoices (%(invoices)s) can be credited: choose the one credited and "
                                  "post the credit note.", invoices=', '.join(candidates.mapped('name'))))
            else:
                problems.append(_("no invoice of the order has the refunded quantities left to credit: set the "
                                  "invoice credited and post the credit note."))
        line_vals = []
        for sale_line, quantity, options in refunded:
            if invoice:
                quantity = min(quantity, self._connector_quantities_left(invoice).get(sale_line, 0.0))
                if quantity <= 0:
                    continue
            price_unit = options.get('price_unit')
            line_vals.append({
                'product_id': sale_line.product_id.id,
                'name': sale_line.name,
                'quantity': quantity,
                'price_unit': sale_line.price_unit if price_unit is None else price_unit,
                'discount': sale_line.discount if price_unit is None else 0.0,
                'tax_ids': [fields.Command.set(sale_line.tax_ids.ids)],
                'sale_line_ids': [fields.Command.link(sale_line.id)],
            })
            discount = options.get('discount')
            if discount and not self.currency_id.is_zero(discount) and discount_product:
                line_vals.append({
                    'product_id': discount_product.id,
                    'name': _("Discount: %(item)s", item=sale_line.name),
                    'quantity': 1,
                    'price_unit': -discount,
                    'tax_ids': [fields.Command.set(sale_line.tax_ids.ids)],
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
        for label, amount in extra_lines or []:
            if amount and not self.currency_id.is_zero(amount) and adjustment_product:
                line_vals.append({
                    'product_id': adjustment_product.id,
                    'name': label,
                    'quantity': 1,
                    'price_unit': amount,
                    'tax_ids': [fields.Command.clear()],
                })
        credit_note = Move.with_company(self.company_id).create({
            'move_type': 'out_refund',
            'partner_id': self.partner_invoice_id.id,
            'invoice_origin': self.name,
            'ref': ref,
            'reversed_entry_id': invoice.id or False,
            'currency_id': self.currency_id.id,
            'journal_id': (invoice or invoices[:1]).journal_id.id,
            'narration': narration,
            'invoice_line_ids': [fields.Command.create(vals) for vals in line_vals],
            **(extra_vals or {}),
        })
        difference = self.currency_id.round(total - credit_note.amount_total)
        if not self.currency_id.is_zero(difference) and adjust and adjustment_product:
            credit_note.invoice_line_ids = [fields.Command.create({
                'product_id': adjustment_product.id,
                'name': _("Refund adjustment"),
                'quantity': 1,
                'price_unit': difference,
                'tax_ids': [fields.Command.clear()],
            })]
        if self.currency_id.compare_amounts(credit_note.amount_total, total) != 0:
            problems.append(_("its total (%(odoo)s) is not the amount refunded by the shop (%(shop)s).",
                              odoo=self.currency_id.format(credit_note.amount_total),
                              shop=self.currency_id.format(total)))
        # the shop rounds its taxes its own way: a cent per taxed line is a rounding, not a difference; the
        # taxes of Odoo are kept as Odoo computes them
        taxed = credit_note.invoice_line_ids.filtered(lambda l: l.display_type == 'product' and l.tax_ids)
        if tax_total is not None and self.currency_id.compare_amounts(
                abs(credit_note.amount_tax - tax_total), 0.01 * max(len(taxed), 1)) > 0:
            problems.append(_("its taxes (%(odoo)s) are not the taxes refunded by the shop (%(shop)s).",
                              odoo=self.currency_id.format(credit_note.amount_tax),
                              shop=self.currency_id.format(tax_total)))
        if problems:
            message = _("The credit note %(move)s of %(ref)s stays in draft: %(problems)s",
                        move=credit_note.display_name, ref=ref, problems=' '.join(problems))
            self.message_post(body=message)
            if backend := self._connector_backend():
                self.env['om.connector.mismatch']._connector_add(backend, 'total', message, order=self)
        elif post:
            credit_note.action_post()
        return credit_note

    def _connector_quantities_left(self, invoice):
        """ ``{sale order line: quantity}`` invoiced by ``invoice`` and not credited yet by its credit notes
        (those not cancelled). """
        self.ensure_one()
        left = defaultdict(float)
        for line in invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            for sale_line in line.sale_line_ids:
                left[sale_line] += line.quantity
        credit_notes = self.env['account.move'].search([('reversed_entry_id', '=', invoice.id),
                                                        ('move_type', '=', 'out_refund'), ('state', '!=', 'cancel')])
        for line in credit_notes.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            for sale_line in line.sale_line_ids:
                left[sale_line] -= line.quantity
        return left

    def _connector_refund_invoices(self, invoices, refunded):
        """ The invoices of ``invoices`` a refund of ``refunded`` (``[(sale line, quantity, options)]``)
        can credit: not fully credited yet, with the refunded quantities left to credit. """
        self.ensure_one()
        found = self.env['account.move']
        precision = self.env['decimal.precision'].precision_get('Product Unit')
        for invoice in invoices:
            credited = sum(self.env['account.move'].search([
                ('reversed_entry_id', '=', invoice.id), ('move_type', '=', 'out_refund'),
                ('state', '!=', 'cancel')]).mapped('amount_total'))
            if invoice.currency_id.compare_amounts(credited, invoice.amount_total) >= 0:
                continue
            left = self._connector_quantities_left(invoice)
            if all(float_compare(left.get(line, 0.0), quantity, precision_digits=precision) >= 0
                   for line, quantity, _options in refunded):
                found |= invoice
        return found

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

    connector_discounted_line_id = fields.Many2one(
        'sale.order.line', string='Discount Of', readonly=True, copy=False, index='btree_not_null',
        ondelete='cascade', help="The line of the order this line is the discount of, as the shop gave it.")

    def _connector_discount_line(self, amount, product):
        """ The discount line of this line: ``amount`` (taxes included or not as the price of this line)
        off, on ``product`` (the Discount Product of the store), with the taxes of this line, right after
        it. Its account is the income account of ``product``. """
        self.ensure_one()
        return self.create({
            'order_id': self.order_id.id,
            'product_id': product.id,
            'name': _("Discount: %(item)s", item=self.name),
            'product_uom_qty': 1,
            'price_unit': -amount,
            'tax_ids': [fields.Command.set(self.tax_ids.ids)],
            'connector_discounted_line_id': self.id,
            'sequence': self.sequence,
        })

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
