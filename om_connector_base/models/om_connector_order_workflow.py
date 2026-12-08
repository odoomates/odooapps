import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class OmConnectorOrderWorkflow(models.Model):
    """ What Odoo does with an order imported from a shop or a marketplace: confirm it, invoice
    it, register its payment. A connector picks the workflow of an order, for example from its
    payment method. """
    _name = 'om.connector.order.workflow'
    _description = 'Imported Order Workflow'
    _order = 'sequence, id'
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    confirm_order = fields.Boolean(string='Confirm the Order', default=True)
    create_invoice = fields.Boolean(
        string='Create the Invoice', default=True,
        help="Invoices what can be invoiced: the products invoiced on ordered quantities. Products invoiced on "
             "delivered quantities are invoiced once delivered, as usual.")
    post_invoice = fields.Boolean(string='Post the Invoice', default=True)
    register_payment = fields.Boolean(
        string='Register the Payment', default=True,
        help="When the shop says the order is paid, registers its payment in the journal below.")
    journal_id = fields.Many2one(
        'account.journal', string='Payment Journal', check_company=True,
        domain="[('type', 'in', ('bank', 'cash', 'credit'))]")
    invoice_journal_id = fields.Many2one(
        'account.journal', string='Invoice Journal', check_company=True, domain="[('type', '=', 'sale')]",
        help="The journal of the invoices of the orders of this workflow, unless the order has one. Empty: the "
             "default sales journal.")
    invoice_date_is_order_date = fields.Boolean(
        string='Invoice on the Order Date',
        help="Dates the invoice and the payment on the date of the order, instead of today. A date in a period "
             "locked in Accounting becomes the first open day after the lock date, with a note on the order.")
    picking_policy = fields.Selection(
        [('direct', 'As soon as possible'), ('one', 'When all products are ready')], string='Shipping Policy',
        help="The shipping policy of the orders of this workflow. Empty: the default of the company, as for any "
             "quotation.")
    payment_method_line_id = fields.Many2one(
        'account.payment.method.line', string='Payment Method', check_company=True,
        domain="[('journal_id', '=', journal_id), ('payment_type', '=', 'inbound')]",
        help="The payment method of the payments registered in the payment journal of this workflow. Empty: the "
             "default payment method of the journal.")

    @api.constrains('register_payment', 'journal_id', 'post_invoice')
    def _check_journal(self):
        for workflow in self:
            if workflow.register_payment and (not workflow.journal_id or not workflow.post_invoice):
                raise ValidationError(_(
                    "To register the payments, %(workflow)s needs a payment journal and to post the invoices.",
                    workflow=workflow.name))

    @api.onchange('journal_id')
    def _onchange_journal_id(self):
        if self.payment_method_line_id and self.payment_method_line_id.journal_id != self.journal_id:
            self.payment_method_line_id = False

    def _connector_process(self, order, paid=False, shipped=False):
        """ Run the workflow on a sale order. ``paid``: the shop says the order is paid. ``shipped``: the
        shop shipped the order already: confirming it does not buy, make or dropship its products (see
        ``sale.order.line._prepare_procurement_values``), they are delivered from the stock of its warehouse.

        Each step (confirm, invoice, pay) runs on its own: a step that fails (e.g. a period locked in
        Accounting, a missing account) is noted on the order and the order is kept as the steps before
        left it (see ``sale.order._connector_workflow_step``); the user fixes it and runs the workflow again.
        Gives the posted or draft invoices made. A linked order (update only) is left as it is. """
        self.ensure_one()
        order.ensure_one()
        invoices = self.env['account.move']
        if order.connector_update_only:
            return invoices
        if self.invoice_journal_id and not order.journal_id:
            # every invoice of the order goes to this journal, also those made later (on delivery, by hand)
            order.journal_id = self.invoice_journal_id
        if self.confirm_order and order.state in ('draft', 'sent'):
            if self.picking_policy and order.picking_policy != self.picking_policy:
                order.picking_policy = self.picking_policy
            confirm = order.with_context(connector_shipped=True) if shipped else order
            # confirming sets the order date to now: the shop's date is kept, for the invoice dated on it
            date_order = order.date_order
            order._connector_workflow_step(_("Confirm the order"), confirm.action_confirm)
            if order.date_order != date_order:
                order.date_order = date_order
        if order.state != 'sale' or not self.create_invoice:
            return invoices
        if order.invoice_status == 'to invoice':
            invoices = order._connector_workflow_step(_("Create the invoice"), self._connector_invoice, order) \
                or invoices
        if paid and self.register_payment:
            order._connector_workflow_step(_("Register the payment"), self._connector_register_payment, order)
        return invoices

    def _connector_invoice(self, order):
        """ Invoice what ``order`` has to invoice, dated as the workflow says (``_connector_invoice_date``),
        and post it when the workflow posts. Gives the invoices. """
        self.ensure_one()
        invoices = order._create_invoices()
        if self.invoice_date_is_order_date:
            for invoice in invoices:
                date = self._connector_open_date(order, fields.Date.context_today(self, order.date_order),
                                                 invoice.journal_id, has_tax=bool(invoice.invoice_line_ids.tax_ids),
                                                 what=_("The invoice %(invoice)s", invoice=invoice.display_name))
                invoice.invoice_date = date
        if self.post_invoice and order.connector_total_mismatch:
            # the total of the order is not the one of the shop: the user checks before posting
            for invoice in invoices:
                order.message_post(body=_(
                    "The invoice %(invoice)s stays in draft: the total of this order is not the total of the shop. "
                    "Check it, then post it.", invoice=invoice._get_html_link()))
        elif self.post_invoice:
            invoices.action_post()
        return invoices

    @api.model
    def _connector_open_date(self, order, date, journal, has_tax=False, what=None):
        """ ``date``, or the first open day after the lock dates of Accounting when ``date`` is in a locked
        period of ``journal`` (with a note on ``order`` about ``what``): an entry is never refused because the
        order is old. """
        lock_dates = order.company_id._get_violated_lock_dates(date, has_tax, journal)
        if not lock_dates:
            return date
        open_date = lock_dates[-1][0] + timedelta(days=1)
        order.message_post(body=_(
            "%(what)s is dated %(open)s instead of %(date)s, the date of the order: the period is locked in "
            "Accounting (%(locks)s).", what=what or _("The entry"), open=open_date, date=date,
            locks=self.env['res.company']._format_lock_dates(lock_dates)))
        return open_date

    def _connector_register_payment(self, order, amount=None, journal=None):
        """ Pay the open posted invoices of ``order``: all that is due, or ``amount``, in the payment
        journal of the workflow or in ``journal``. Never for a linked order (update only). """
        self.ensure_one()
        if order.connector_update_only:
            return self.env['account.payment']
        invoices = order.invoice_ids.filtered(
            lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
            and m.payment_state != 'reversed' and not m.currency_id.is_zero(m.amount_residual))
        journal = journal or self.journal_id
        if not invoices or not journal:
            return self.env['account.payment']
        if amount is not None and order.currency_id.compare_amounts(amount, 0) <= 0:
            return self.env['account.payment']
        pending = self._connector_pending_payments(invoices)
        due = sum(invoices.mapped('amount_residual')) - pending
        if invoices[0].currency_id.compare_amounts(due, 0) <= 0:
            return self.env['account.payment']
        date = fields.Date.context_today(self, order.date_order) if self.invoice_date_is_order_date \
            else fields.Date.context_today(self)
        date = self._connector_open_date(order, date, journal, what=_("The payment"))
        vals = {'journal_id': journal.id, 'payment_date': date, 'group_payment': True}
        if amount is not None or pending:
            vals['amount'] = due if amount is None else min(amount, due)
            vals['payment_difference_handling'] = 'open'
        if self.payment_method_line_id and self.payment_method_line_id.journal_id == journal:
            vals['payment_method_line_id'] = self.payment_method_line_id.id
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoices.ids).create(vals)
        return wizard._create_payments()

    @api.model
    def _connector_pending_payments(self, invoices):
        """ Amount of the payments matched with ``invoices`` that have no journal entry (journals
        without an outstanding account): they do not lower the residual of the invoices. """
        payments = invoices.matched_payment_ids.filtered(
            lambda p: not p.move_id and p.state not in ('draft', 'canceled', 'rejected'))
        return sum(payments.mapped('amount'))

    def _connector_refund_payment(self, credit_note, amount=None, journal=None):
        """ Pay back a posted credit note: all of it, or ``amount``. Never for a credit note of a
        linked order (update only). """
        self.ensure_one()
        if credit_note.invoice_line_ids.sale_line_ids.order_id.filtered('connector_update_only'):
            return self.env['account.payment']
        journal = journal or self.journal_id
        if credit_note.state != 'posted' or credit_note.payment_state not in ('not_paid', 'partial') or not journal:
            return self.env['account.payment']
        vals = {'journal_id': journal.id, 'payment_date': fields.Date.context_today(self)}
        if amount is not None:
            vals['amount'] = min(amount, credit_note.amount_residual)
            vals['payment_difference_handling'] = 'open'
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=credit_note.ids).create(vals)
        return wizard._create_payments()
