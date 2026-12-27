from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .. import sepa_dd


class SddCollect(models.TransientModel):
    _name = 'om.sdd.collect'
    _description = 'Collect Invoices by SEPA Direct Debit'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    journal_id = fields.Many2one(
        'account.journal', string='Bank', required=True, check_company=True,
        compute='_compute_journal_id', store=True, readonly=False, precompute=True,
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]")
    payment_method_line_id = fields.Many2one(
        'account.payment.method.line', compute='_compute_payment_method_line_id')
    collection_date = fields.Date(
        required=True, default=lambda self: self._default_collection_date(),
        help="The date the customers are debited.")
    due_date = fields.Date(
        string='Invoices Due Until', required=True, compute='_compute_due_date', store=True, readonly=False,
        precompute=True)
    send_prenotifications = fields.Boolean(
        string='Send Pre-notifications', default=lambda self: self.env.company.om_sdd_prenotification_email,
        help="Email each customer the amount and the date of the collection now.")
    invoice_ids = fields.Many2many(
        'account.move', string='Invoices', compute='_compute_invoice_ids', store=True, readonly=False)

    @api.model
    def _default_collection_date(self):
        today = fields.Date.context_today(self)
        return max(sepa_dd.earliest_collection_date(today),
                   today + timedelta(days=self.env.company.om_sdd_prenotification_days))

    @api.depends('company_id')
    def _compute_journal_id(self):
        for wizard in self:
            journals = self.env['account.journal'].search(
                [('type', '=', 'bank'), ('company_id', '=', wizard.company_id.id)])
            wizard.journal_id = journals.filtered('om_sdd_enabled')[:1] or journals[:1]

    @api.depends('journal_id')
    def _compute_payment_method_line_id(self):
        for wizard in self:
            wizard.payment_method_line_id = wizard.journal_id.inbound_payment_method_line_ids.filtered(
                lambda line: line.code == 'sepa_dd')[:1]

    @api.depends('collection_date')
    def _compute_due_date(self):
        for wizard in self:
            wizard.due_date = wizard.collection_date

    @api.depends('company_id', 'due_date', 'collection_date')
    def _compute_invoice_ids(self):
        for wizard in self:
            wizard.invoice_ids = wizard._om_find_invoices() if wizard.due_date and wizard.collection_date else False

    def _om_find_invoices(self):
        """ The open customer invoices due by the date, in EUR, of customers with a mandate usable on the
        collection date, not already in a direct debit collection. """
        self.ensure_one()
        invoices = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('company_id', '=', self.company_id.id),
            ('currency_id.name', '=', 'EUR'),
            ('invoice_date_due', '<=', self.due_date),
            ('amount_residual', '>', 0),
        ], order='invoice_date_due, id')
        mandates = self.env['om.sdd.mandate'].search([
            ('company_id', '=', self.company_id.id), ('state', '=', 'active'),
            ('partner_id', 'in', invoices.commercial_partner_id.ids),
        ])
        usable = mandates.filtered(lambda mandate: not mandate._om_is_usable(self.collection_date))
        return invoices.filtered(
            lambda invoice: invoice.commercial_partner_id in usable.partner_id
            and not invoice.matched_payment_ids.filtered(
                lambda payment: payment.payment_method_code == 'sepa_dd'
                and payment.state not in ('canceled', 'rejected')))

    def action_collect(self):
        self.ensure_one()
        if not self.payment_method_line_id:
            raise UserError(self.env._('Add the payment method SEPA Direct Debit to the Incoming Payments of '
                                       'the bank %s.',
                                       self.journal_id.display_name))
        if not self.invoice_ids:
            raise UserError(self.env._('No invoice to collect: no open invoice in EUR due by this date for a customer '
                                       'with an active mandate.'))
        register = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=self.invoice_ids.ids,
        ).create({
            'journal_id': self.journal_id.id,
            'payment_method_line_id': self.payment_method_line_id.id,
            'payment_date': self.collection_date,
            'group_payment': False,
            'om_create_batch': True,
        })
        payments = register._create_payments()
        if self.send_prenotifications:
            payments._om_sdd_send_prenotification()
        return {
            'name': self.env._('Direct Debit Collection'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.batch.payment',
            'res_id': register.om_batch_id.id,
            'views': [(False, 'form')],
        }
