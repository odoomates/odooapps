import csv
import io
from datetime import timedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_is_zero


class OmFoodicsBackend(models.Model):
    """ The switch from Foodics to Odoo: menu, people, balances, history, then the cutover day. Each
    step can run again: what is linked already is not made twice. """
    _inherit = 'om.foodics.backend'  # pylint: disable=consider-merging-classes-inherited

    cutover_date = fields.Date(string='Cutover Day',
                               help="The first day of selling in Odoo. The opening balances are dated on it.")
    summary_from = fields.Date(string='Daily Summaries From',
                               help="From this business day, one summary order per branch and day (accounting and "
                                    "reports right, fast). Empty: no summaries.")
    full_from = fields.Date(string='Full Orders From',
                            help="From this business day, every order one by one (customer history). The days "
                                 "before it are summaries. Empty: no full orders.")
    balance_account_id = fields.Many2one('account.account', string='Counterpart Account', check_company=True,
                                         help="The account credited by the opening balances of the house accounts "
                                              "(e.g. an opening balance or suspense account).")
    balance_journal_id = fields.Many2one('account.journal', string='Opening Journal', check_company=True,
                                         domain="[('type', '=', 'general')]")
    balance_move_id = fields.Many2one('account.move', string='Opening Balances Entry', readonly=True, copy=False)
    balance_total = fields.Monetary(string='House Account Balances', compute='_compute_balance_total')
    switch_menu_on = fields.Datetime(string='Menu Step Done On', readonly=True, copy=False)
    switch_people_on = fields.Datetime(string='People Step Done On', readonly=True, copy=False)
    switch_history_on = fields.Datetime(string='History Queued On', readonly=True, copy=False)
    switch_stop_confirmed = fields.Boolean(string='Selling on Foodics Stopped', copy=False,
                                           help="Tick when no more sales are made on Foodics: the final catch-up "
                                                "brings the last ones.")
    switch_catchup_on = fields.Datetime(string='Final Catch-up Queued On', readonly=True, copy=False)
    switch_stock_counted = fields.Boolean(string='Stock Counted in Odoo', copy=False)
    switch_report_id = fields.Many2one('ir.attachment', readonly=True, copy=False)
    switched_on = fields.Datetime(readonly=True, copy=False)

    def _compute_balance_total(self):
        for backend in self:
            backend.balance_total = sum(self.env['om.foodics.customer'].search(
                [('backend_id', '=', backend.id)]).mapped('house_balance'))

    def _fdk_switch_write(self, vals):
        return self.with_context(om_foodics_switching=True).write(vals)

    def _fdk_check_switch(self):
        for backend in self:
            if backend.mode != 'switch':
                raise UserError(self.env._("Set the mode of %(account)s to Switch first.",
                                           account=backend.display_name))

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    def action_switch_menu(self):
        """ Step 1: branches, payment methods, points of sale, then the menu (queued). """
        self._fdk_check_switch()
        for backend in self:
            backend.action_connect()
            backend.action_create_payment_methods()
            backend.action_create_points_of_sale()
            backend._connector_enqueue_once('_connector_job_import_menu', name=self.env._("Import the menu"))
            backend._fdk_switch_write({'switch_menu_on': fields.Datetime.now()})
        return self._fdk_notify(self.env._("Points of sale ready; the menu import is queued."))

    def action_switch_people(self):
        """ Step 2: the customers, with their house account balances. """
        self._fdk_check_switch()
        for backend in self:
            backend._connector_enqueue_once('_connector_job_import_customers',
                                            name=self.env._("Import the customers"))
            backend._fdk_switch_write({'switch_people_on': fields.Datetime.now()})
        return self._fdk_notify(self.env._("The customer import is queued."))

    def action_switch_balances(self):
        """ Step 3: one draft entry with what each customer owes on the house account, on the cutover
        day. Made again while it is a draft. """
        self._fdk_check_switch()
        self.ensure_one()
        if not self.balance_account_id:
            raise UserError(self.env._("Choose the counterpart account of the opening balances."))
        if self.balance_move_id and self.balance_move_id.state != 'draft':
            raise UserError(self.env._("The opening balances entry %(move)s is posted already.",
                                       move=self.balance_move_id.name))
        customers = self.env['om.foodics.customer'].search([('backend_id', '=', self.id)]).filtered(
            lambda c: c.record_id and not float_is_zero(c.house_balance, precision_rounding=self.currency_id.rounding))
        if not customers:
            raise UserError(self.env._("No customer owes anything on a house account (import the customers first)."))
        journal = self.balance_journal_id or self.env['account.journal'].search(
            [('type', '=', 'general'), ('company_id', '=', self.company_id.id)], limit=1)
        lines = []
        for customer in customers:
            partner = customer.record_id.with_company(self.company_id)
            amount = self.currency_id.round(customer.house_balance)
            lines.append(Command.create({
                'account_id': partner.property_account_receivable_id.id, 'partner_id': partner.id,
                'name': self.env._("House account balance in Foodics"),
                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0)}))
        total = sum(self.currency_id.round(c.house_balance) for c in customers)
        lines.append(Command.create({
            'account_id': self.balance_account_id.id, 'name': self.env._("House account balances from Foodics"),
            'debit': max(-total, 0.0), 'credit': max(total, 0.0)}))
        if self.balance_move_id:
            self.balance_move_id.unlink()
        move = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'entry', 'journal_id': journal.id,
            'date': self.cutover_date or fields.Date.context_today(self),
            'ref': self.env._("Opening balances of the Foodics house accounts"), 'line_ids': lines})
        self._fdk_switch_write({'balance_move_id': move.id})
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': move.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    def action_switch_history(self):
        """ Step 4: the past sales, as daily summaries and/or full orders, up to the day before the
        cutover (or yesterday). """
        self._fdk_check_switch()
        self.ensure_one()
        if not self.summary_from and not self.full_from:
            raise UserError(self.env._("Choose from when the history comes: daily summaries, full orders, or both."))
        end = (self.cutover_date or self._fdk_today()) - timedelta(days=1)
        jobs = self.env['om.connector.job']
        if self.summary_from:
            summary_end = min(end, self.full_from - timedelta(days=1)) if self.full_from else end
            if self.summary_from <= summary_end:
                jobs |= self._fdk_enqueue_range(self.summary_from, summary_end, summary=True)
        if self.full_from and self.full_from <= end:
            jobs |= self._fdk_enqueue_range(self.full_from, end)
        self._fdk_switch_write({'switch_history_on': fields.Datetime.now()})
        return self._fdk_notify(self.env._("%(count)s business days queued.", count=len(jobs)))

    def action_switch_catchup(self):
        """ Cutover day: the last sales of every branch, up to now, once selling on Foodics stopped. """
        self._fdk_check_switch()
        self.ensure_one()
        if not self.switch_stop_confirmed:
            raise UserError(self.env._("Stop selling on Foodics first, and tick it."))
        today = self._fdk_today()
        jobs = self.env['om.connector.job']
        for branch in self.branch_ids.filtered('import_orders'):
            start = (branch.last_day + timedelta(days=1)) if branch.last_day else (
                self.cutover_date or self.start_date or today)
            day = min(start, today)
            while day <= today:
                jobs |= self._fdk_enqueue_day(branch, day, final=True)
                day += timedelta(days=1)
        self._fdk_switch_write({'switch_catchup_on': fields.Datetime.now()})
        return self._fdk_notify(self.env._("%(count)s business days queued.", count=len(jobs)))

    def action_switch_check(self):
        """ The totals per branch and business day, Foodics against Odoo. """
        self.ensure_one()
        days = self.env['om.foodics.day'].search([('backend_id', '=', self.id)])
        days._compute_odoo()
        action = self.action_open_days()
        action['context'] = {**action['context'], 'search_default_filter_diff': 1}
        return action

    def action_switch_finish(self):
        """ Close the Foodics connection: nothing more is imported, the data stays (read only). """
        self._fdk_check_switch()
        self.ensure_one()
        if not self.switch_catchup_on:
            raise UserError(self.env._("Run the final catch-up first."))
        pending = self.env['om.connector.job'].sudo().search(self._connector_job_domain()
                                                             + [('state', '=', 'pending')])
        if pending:
            raise UserError(self.env._("%(count)s jobs are still to do: wait for them, or cancel them.",
                                       count=len(pending)))
        if not self.switch_report_id:
            self.action_switch_report()
        self._fdk_switch_write({'mode': 'switched', 'switched_on': fields.Datetime.now(),
                                'master_auto_import': False, 'order_auto_import': False})
        self._fdk_log(self.env._("Switched to Odoo: the Foodics connection is closed."))
        return True

    def action_switch_reopen(self):
        """ Back to the switch mode (e.g. a day to import again). """
        self.filtered(lambda b: b.mode == 'switched')._fdk_switch_write({'mode': 'switch'})
        return True

    # ------------------------------------------------------------------
    # Switch report: the mappings and the totals, kept on the company
    # ------------------------------------------------------------------

    def _fdk_report_models(self):
        """ The links written in the switch report; the bridges add theirs. """
        return ['om.foodics.branch', 'om.foodics.payment.method', 'om.foodics.tax', 'om.foodics.category',
                'om.foodics.product', 'om.foodics.customer', 'om.foodics.session', 'om.foodics.order']

    def action_switch_report(self):
        """ A CSV file with what came from Foodics: the links (Foodics ID -> Odoo record), the totals per
        branch and day, the house account balances. Kept as an attachment of the company, so that it stays
        after the app is uninstalled. """
        self.ensure_one()
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(['section', 'foodics_id', 'name', 'odoo_model', 'odoo_id', 'odoo_name', 'value', 'value_2'])
        for model in self._fdk_report_models():
            Binding = self.env[model]
            field = Binding._fields[Binding._connector_record_field]
            for binding in Binding.with_context(active_test=False).search([('backend_id', '=', self.id)]):
                record = binding[Binding._connector_record_field]
                writer.writerow([model.removeprefix('om.foodics.'), binding.external_id, binding.name or '',
                                 field.comodel_name, record[:1].id or '', record[:1].display_name or '',
                                 binding._fdk_report_value(), ''])
        for day in self.env['om.foodics.day'].search([('backend_id', '=', self.id)], order='business_date'):
            writer.writerow(['day', day.branch_id.external_id, day.branch_id.name, '', '',
                             fields.Date.to_string(day.business_date), day.foodics_total, day.odoo_total])
        name = f"foodics_switch_{(self.business_name or self.name).replace(' ', '_')}_" \
               f"{fields.Date.to_string(fields.Date.context_today(self))}.csv"
        attachment = self.env['ir.attachment'].create({
            'name': name, 'type': 'binary', 'mimetype': 'text/csv',
            'raw': buffer.getvalue().encode(),
            'res_model': 'res.company', 'res_id': self.company_id.id})
        self._fdk_switch_write({'switch_report_id': attachment.id})
        return {'type': 'ir.actions.act_url', 'target': 'download',
                'url': f'/web/content/{attachment.id}?download=true'}
