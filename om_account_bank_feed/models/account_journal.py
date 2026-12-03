from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    bank_feed_account_ids = fields.One2many('bank.feed.account', 'journal_id', string='Bank Feed Accounts')
    bank_feed_account_id = fields.Many2one(
        'bank.feed.account', string='Bank Feed Account', compute='_compute_bank_feed')
    bank_feed_connection_id = fields.Many2one(
        'bank.feed.connection', string='Bank Feed Connection', compute='_compute_bank_feed')
    bank_feed_state = fields.Selection(
        selection=lambda self: self.env['bank.feed.connection']._fields['state'].selection,
        string='Bank Feed Status', compute='_compute_bank_feed')
    bank_feed_last_sync = fields.Datetime(string='Bank Feed Last Sync', compute='_compute_bank_feed')
    bank_feed_consent_expiry_date = fields.Date(string='Bank Feed Consent Expiry', compute='_compute_bank_feed')
    bank_feed_balance_mismatch = fields.Boolean(string='Bank Feed Balance Mismatch', compute='_compute_bank_feed')

    # deferred debit card: the card transactions stay in this journal, the bank debits their total once a month
    bank_feed_settlement_journal_id = fields.Many2one(
        'account.journal', string='Deferred Debit Card, Settled From', check_company=True,
        domain="[('type', '=', 'bank'), ('id', '!=', id)]",
        help="For a deferred debit card: the bank journal on which the bank debits the total of the card "
             "transactions once a month. That debit is recognised and booked as a transfer between the two "
             "journals, so that the expenses are not counted twice.")
    bank_feed_settlement_mode = fields.Selection([
        ('suggest', 'Suggest, Confirm by Hand'),
        ('auto', 'Book Automatically'),
    ], string='Settlement Booking', default='suggest',
        help="Suggest: the settlement found on the bank journal waits for a click on Confirm. Book "
             "Automatically: it is booked at once when its amount equals the card total of one period only.")
    bank_feed_settlement_tolerance = fields.Monetary(
        string='Settlement Tolerance', currency_field='bank_feed_settlement_currency_id', default=0.0,
        help="The largest difference accepted between the debit on the bank journal and the card total.")
    bank_feed_settlement_currency_id = fields.Many2one(
        'res.currency', compute='_compute_bank_feed_settlement_currency_id')
    bank_feed_settlement_label = fields.Char(
        string='Settlement Label Contains',
        help="Optional: a text the label or the reference of the debit on the bank journal contains (case and "
             "spaces ignored). When set, only such debits are settlements, and a debit with this text whose "
             "amount does not equal the card total is reported instead of being booked.")
    bank_feed_settlement_days = fields.Integer(
        string='Settlement Window (Days)', default=10,
        help="The debit arrives on the bank journal at most this number of days after the last card "
             "transaction of the period it settles.")
    bank_feed_settlement_count = fields.Integer(compute='_compute_bank_feed_settlement_count')

    @api.depends('currency_id', 'company_id')
    def _compute_bank_feed_settlement_currency_id(self):
        for journal in self:
            journal.bank_feed_settlement_currency_id = journal.currency_id or journal.company_id.currency_id

    def _compute_bank_feed_settlement_count(self):
        counts = dict(self.env['bank.feed.card.settlement']._read_group(
            [('card_journal_id', 'in', self.ids)], ['card_journal_id'], ['__count']))
        for journal in self:
            journal.bank_feed_settlement_count = counts.get(journal, 0)

    @api.constrains('bank_feed_settlement_journal_id', 'type', 'currency_id', 'bank_feed_settlement_days',
                    'bank_feed_settlement_tolerance')
    def _check_bank_feed_settlement_journal(self):
        for journal in self.filtered('bank_feed_settlement_journal_id'):
            bank = journal.bank_feed_settlement_journal_id
            if journal.type not in ('bank', 'credit'):
                raise ValidationError(self.env._('Only a bank or credit card journal is a deferred debit card.'))
            if bank == journal or bank.type != 'bank':
                raise ValidationError(self.env._(
                    'A deferred debit card is settled from another bank journal, not from %s.', bank.display_name))
            card_currency = journal.currency_id or journal.company_id.currency_id
            bank_currency = bank.currency_id or bank.company_id.currency_id
            if card_currency != bank_currency:
                raise ValidationError(self.env._(
                    'The card journal %(card)s and the bank journal %(bank)s must be in the same currency.',
                    card=journal.display_name, bank=bank.display_name))
            if journal.bank_feed_settlement_days < 0 or journal.bank_feed_settlement_tolerance < 0:
                raise ValidationError(self.env._('The settlement window and tolerance cannot be negative.'))

    def _get_bank_statements_available_sources(self):
        return super()._get_bank_statements_available_sources() + [('bank_feed', self.env._('Bank Feed'))]

    @api.depends('bank_feed_account_ids.last_sync', 'bank_feed_account_ids.balance_mismatch',
                 'bank_feed_account_ids.connection_id.state')
    def _compute_bank_feed(self):
        for journal in self:
            account = journal.sudo().bank_feed_account_ids[:1]
            connection = account.connection_id
            journal.bank_feed_account_id = account
            journal.bank_feed_connection_id = connection
            journal.bank_feed_state = connection.state or False
            journal.bank_feed_last_sync = account.last_sync or connection.last_sync
            journal.bank_feed_consent_expiry_date = connection.consent_expiry_date
            journal.bank_feed_balance_mismatch = account.balance_mismatch

    def action_bank_feed_connect(self):
        """ Connect the bank of this journal through a bank feed provider """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Connect a Bank Feed'),
            'res_model': 'bank.feed.connect.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_journal_id': self.id, 'dialog_size': 'extra-large'},
        }

    def action_bank_feed_sync(self):
        self.ensure_one()
        return self.bank_feed_connection_id.action_sync()

    def action_bank_feed_open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'bank.feed.connection',
            'res_id': self.bank_feed_connection_id.id,
            'view_mode': 'form',
        }

    def action_bank_feed_renew(self):
        self.ensure_one()
        return self.bank_feed_connection_id.action_renew()

    def action_bank_feed_disconnect(self):
        """ Stop the bank feed of this journal; the connection is removed at the provider when it feeds no
        other journal """
        self.ensure_one()
        account = self.bank_feed_account_id
        connection = account.connection_id
        connection._check_manager()
        if not connection:
            return False
        if connection.account_ids.journal_id == self:
            connection.action_disconnect()
        else:
            account.sudo().journal_id = False
            connection.message_post(body=self.env._(
                'The journal %(journal)s no longer receives the transactions of %(account)s.',
                journal=self.display_name, account=account.display_name))
        return True

    def action_bank_feed_find_settlements(self):
        """ Look for the settlement of this deferred debit card on its bank journal now """
        self.ensure_one()
        self.env['bank.feed.connection']._check_manager()
        settlements = self.env['bank.feed.card.settlement']._find_settlements(self)
        return self.action_bank_feed_view_settlements() if settlements else {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'type': 'info', 'message': self.env._(
                'No debit on %s matches the card total of a period.', self.bank_feed_settlement_journal_id.display_name)},
        }

    def action_bank_feed_view_settlements(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_account_bank_feed.action_bank_feed_card_settlement')
        action['domain'] = [('card_journal_id', '=', self.id)]
        action['context'] = {'create': False}
        return action
