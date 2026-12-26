import logging
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command

_logger = logging.getLogger(__name__)

# first codes of the new accounts when the chart has no account of that type
DEFAULT_CODES = {
    'asset_receivable': '121100', 'asset_cash': '101500', 'asset_current': '110100', 'asset_non_current': '160100',
    'asset_prepayments': '140100', 'asset_fixed': '150100', 'liability_payable': '211100',
    'liability_credit_card': '218100', 'liability_current': '230100', 'liability_non_current': '250100',
    'equity': '301100', 'equity_unaffected': '999900', 'income': '400100', 'income_other': '420100',
    'expense': '600100', 'expense_other': '640100', 'expense_depreciation': '660100',
    'expense_direct_cost': '500100', 'off_balance': '900100',
}


class OmAccountConnectorPostingMixin(models.AbstractModel):
    """ The accounting side of an import: the accounts and journals it needs, the opening entry, the trial balance
    check and the posting of the documents by batch. Inherited next to om.account.connector.import.mixin.

    The model of the source adds check_line_ids, posts one document in _connector_post_document and gives the ones
    left in _connector_documents_to_post. """
    _name = 'om.account.connector.posting.mixin'
    _description = 'Accounting Connector Posting'

    _connector_check_model = ''
    # the external ID of the cron that calls _connector_cron_post
    _connector_post_cron = ''

    cutover_date = fields.Date(string='Cut-over Date',
                               help="Odoo starts on this day: the opening entry is dated the day before.")
    opening_journal_id = fields.Many2one('account.journal',
                                         domain="[('company_id', '=', company_id), ('type', '=', 'general')]")
    difference_account_id = fields.Many2one('account.account', string='Opening Difference Account',
                                            domain="[('company_ids', 'in', company_id)]",
                                            help="Takes the difference in the opening balances of the source.")
    suspense_account_id = fields.Many2one('account.account',
                                          domain="[('company_ids', 'in', company_id)]",
                                          help="Takes the amounts left out of the import when you accept the "
                                               "differences.")
    accept_difference = fields.Boolean(string='Accept the Differences',
                                       help="Post even though the check shows differences: they go to the suspense "
                                            "account.")
    post_batch_size = fields.Integer(string='Documents per Batch', default=200)
    opening_move_id = fields.Many2one('account.move', string='Opening Entry', readonly=True, copy=False)
    check_date = fields.Datetime(string='Checked On', readonly=True, copy=False)

    # ------------------------------------------------------------------------------------------------------------
    # accounts and journals

    def _connector_default_partner_account(self, role):
        """ The receivable or payable account of a new partner of the company. """
        self.ensure_one()
        field = 'property_account_receivable_id' if role == 'receivable' else 'property_account_payable_id'
        partner = self.env['res.partner'].with_company(self.company_id)
        account = partner.new({})[field]
        if not account:
            account = self.env['account.account'].search([
                ('company_ids', 'in', self.company_id.id),
                ('account_type', '=', 'asset_receivable' if role == 'receivable' else 'liability_payable'),
                ('non_trade', '=', False)], limit=1)
        return account

    def _connector_accounts(self):
        return self.env['account.account'].with_company(self.company_id).search(
            [('company_ids', 'in', self.company_id.id)])

    def _connector_uses_codes(self, accounts):
        return sum(1 for account in accounts if account.code) * 2 > len(accounts)

    def _connector_new_code(self, account_type, accounts, used):
        """ A free code after the highest code of the type, if the chart uses codes. """
        if not self._connector_uses_codes(accounts):
            return False
        codes = sorted((account.code for account in accounts if account.account_type == account_type and account.code
                        and account.code.isdigit()), key=lambda code: (len(code), code))
        Account = self.env['account.account'].with_company(self.company_id)
        if codes:
            code = Account._search_new_account_code(codes[-1], cache=set(used) | {codes[-1]})
        else:
            code = Account._search_new_account_code(DEFAULT_CODES.get(account_type, '999000'), cache=set(used))
        used.add(code)
        return code

    def _connector_account_defaults(self):
        """ The accounts proposed for the differences. """
        accounts = self._connector_accounts()
        if not self.difference_account_id:
            self.difference_account_id = accounts.filtered(lambda a: a.account_type == 'equity_unaffected')[:1] or \
                accounts.filtered(lambda a: a.account_type == 'equity')[:1]
        if not self.suspense_account_id:
            self.suspense_account_id = accounts.filtered(
                lambda a: 'suspense' in (a.name or '').lower() and a.account_type == 'liability_current')[:1]

    def _connector_suspense_name(self):
        return self.env._("%s Suspense", self._connector_source)

    def _connector_ensure_suspense(self):
        if self.accept_difference and not self.suspense_account_id:
            vals = {'name': self._connector_suspense_name(), 'account_type': 'liability_current',
                    'company_ids': [Command.link(self.company_id.id)]}
            code = self._connector_new_code('liability_current', self._connector_accounts(), set())
            if code:
                vals['code'] = code
            self.suspense_account_id = self.env['account.account'].create(vals)

    def _connector_ensure_journal(self, field, code, name):
        """ Set a journal field of the import: the journal of this code, made if there is none. """
        if self[field]:
            return
        Journal = self.env['account.journal']
        company = self.company_id
        self[field] = Journal.search([('company_id', '=', company.id), ('code', '=', code)], limit=1) or \
            Journal.create({'name': name, 'code': code, 'type': 'general', 'company_id': company.id})

    def _connector_journal_code(self, name):
        """ A free code for a new bank or cash journal. """
        Journal = self.env['account.journal']
        base = (re.sub(r'[^A-Z0-9]', '', (name or '').upper()) or 'BNK')[:3]
        for index in range(1, 100):
            code = f'{base}{index}'[:5]
            if not Journal.search_count([('company_id', '=', self.company_id.id), ('code', '=', code)]):
                return code
        return False

    # ------------------------------------------------------------------------------------------------------------
    # entries

    def _connector_move_line_vals(self, line):
        """ The values of a journal item from a dictionary: account, amount (debit positive), and if any partner,
        name, date_maturity, currency and amount_currency, analytic. """
        amount = line['amount']
        vals = {
            'account_id': line['account'].id,
            'partner_id': line['partner'].id if line.get('partner') else False,
            'name': line.get('name') or '/',
            'debit': amount if amount > 0 else 0.0,
            'credit': -amount if amount < 0 else 0.0,
        }
        if line.get('date_maturity'):
            vals['date_maturity'] = line['date_maturity']
        foreign = line.get('currency')
        account_currency = line['account'].currency_id
        if foreign and foreign.round(line['amount_currency']) * amount > 0:
            vals.update(currency_id=foreign.id, amount_currency=foreign.round(line['amount_currency']))
        elif account_currency and account_currency != self.currency_id:
            # a revaluation in the source: it moves the amount in the currency of the company only
            vals.update(currency_id=account_currency.id, amount_currency=0.0)
        if line.get('analytic'):
            vals['analytic_distribution'] = line['analytic']
        return vals

    def _connector_create_opening(self, lines, ref):
        """ The opening entry, posted the day before the cut-over date. """
        self.ensure_one()
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': self.opening_journal_id.id,
            'date': self.cutover_date - timedelta(days=1),
            'ref': ref,
            'company_id': self.company_id.id,
            'line_ids': [Command.create(self._connector_move_line_vals(line)) for line in lines],
        })
        move.action_post()
        return move

    def _connector_reconcile(self, bill_line, move_line, bill_name):
        """ Reconcile a payment with its bill, when both are open and on the same account. """
        if bill_line.account_id != move_line.account_id or not bill_line.account_id.reconcile:
            return False
        if bill_line.reconciled or move_line.reconciled or \
                (bill_line.amount_residual > 0) == (move_line.amount_residual > 0):
            return False
        try:
            with self.env.cr.savepoint():
                # the exchange differences are the entries made in the source: none is added
                (bill_line | move_line).with_context(no_exchange_difference=True).reconcile()
        except (UserError, ValidationError) as error:
            self._connector_log(self.env._("Bill %(bill)s not reconciled: %(error)s", bill=bill_name, error=error),
                                'warning', 'post')
            return False
        return True

    # ------------------------------------------------------------------------------------------------------------
    # the check

    def _connector_moves(self):
        """ To override: every entry this import made. """
        return self.opening_move_id

    def _connector_store_check(self, rows):
        """ Keep the rows of the trial balance check; what Odoo holds already on their accounts, outside this import,
        is added. Rows where both sides are zero are left out. Returns how many were kept. """
        self.ensure_one()
        currency = self.currency_id
        Check = self.env[self._connector_check_model]
        balance_field = Check._connector_balance_field
        account_ids = [values['account_id'] for values in rows if values['account_id']]
        existing = {account.id: balance for account, balance in self.env['account.move.line']._read_group(
            [('account_id', 'in', account_ids), ('parent_state', '=', 'posted'),
             ('company_id', '=', self.company_id.id), ('date', '<', self.cutover_date),
             ('move_id', 'not in', self._connector_moves().ids)],
            ['account_id'], ['balance:sum'])} if account_ids else {}
        self.check_line_ids.unlink()
        vals_list = []
        for values in rows:
            if currency.is_zero(values[balance_field]) and currency.is_zero(values['posted_balance']):
                continue
            vals_list.append({
                **values,
                'import_id': self.id,
                balance_field: currency.round(values[balance_field]),
                'posted_balance': currency.round(values['posted_balance']),
                'existing_balance': currency.round(existing.get(values['account_id'], 0.0)),
            })
        Check.create(vals_list)
        self.check_date = fields.Datetime.now()
        return len(vals_list)

    # ------------------------------------------------------------------------------------------------------------
    # posting

    def _connector_trigger_posting(self):
        self.env.ref(self._connector_post_cron)._trigger()

    def _connector_documents_to_post(self, limit=None):
        """ To override: the documents left to import, the oldest first. """
        raise NotImplementedError

    def _connector_post_document(self, document):
        """ To override: import one document. """
        raise NotImplementedError

    def _connector_posting_done(self):
        """ Hook: every document of the run was imported, or is in error. """
        self.state = 'done'

    def _connector_post_batch(self, limit=None):
        """ Post up to limit documents; each in its own savepoint, an error marks the document only. """
        self.ensure_one()
        documents = self._connector_documents_to_post(limit or self.post_batch_size or 200)
        for document in documents:
            try:
                with self.env.cr.savepoint():
                    self._connector_post_document(document)
            except Exception as error:  # pylint: disable=broad-except
                _logger.info("%s document %s not imported: %s", self._connector_source, document.id, error)
                document.write({'state': 'error', 'error_message': str(error)})
        if not self._connector_documents_to_post(1):
            self._connector_posting_done()
        return len(documents)

    @api.model
    def _connector_cron_post(self):
        Cron = self.env['ir.cron']
        for record in self.search([('state', '=', 'posting')]):
            while record.state == 'posting':
                processed = record.with_company(record.company_id)._connector_post_batch()
                remaining = len(record._connector_documents_to_post())
                if Cron._commit_progress(processed, remaining=remaining) <= 0:
                    return
