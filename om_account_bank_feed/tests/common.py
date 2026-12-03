from datetime import timedelta
from unittest.mock import patch

from odoo import fields

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_account_bank_feed.models.bank_feed_connection import BankFeedConnection


class BankFeedCommon(AccountTestInvoicingCommon):
    """ A provider answering from ``cls.feed_accounts`` and ``cls.feed_transactions`` instead of a bank """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.feed_accounts = []
        cls.feed_transactions = {}
        provider = cls.env['bank.feed.connection']._fields['provider']
        selection = [*provider.selection, ('mock', 'Mock')]
        cls.startClassPatcher(patch.object(provider, 'selection', selection))
        cls.startClassPatcher(patch.object(provider, '_selection', dict(selection)))
        cls.startClassPatcher(patch.object(
            BankFeedConnection, '_provider_fetch_accounts', lambda self: [dict(values) for values in cls.feed_accounts]))
        cls.startClassPatcher(patch.object(
            BankFeedConnection, '_provider_fetch_transactions',
            lambda self, account, date_from: [dict(transaction) for transaction in
                                              cls.feed_transactions.get(account.provider_account_ref, [])
                                              if transaction['date'] >= date_from]))
        cls.startClassPatcher(patch.object(BankFeedConnection, '_provider_refresh', lambda self: True))
        cls.startClassPatcher(patch.object(
            BankFeedConnection, '_provider_start_consent', lambda self, return_url: 'https://provider.test/consent'))

        cls.today = fields.Date.context_today(cls.env['bank.feed.connection'])
        cls.bank_journal = cls.company_data['default_journal_bank']
        cls.connection = cls.env['bank.feed.connection'].create({
            'name': 'Main Bank',
            'provider': 'mock',
            'state': 'connected',
            'provider_reference': 'conn-1',
        })

    def setUp(self):
        super().setUp()
        self.feed_accounts.clear()
        self.feed_transactions.clear()

    def day(self, offset):
        return self.today + timedelta(days=offset)

    def add_feed_account(self, ref, journal, balance=None, sync_start_date=None):
        values = {'ref': ref, 'name': f'Account {ref}', 'currency_code': journal.currency_id.name
                  or journal.company_id.currency_id.name}
        if balance is not None:
            values['balance'] = balance
        self.feed_accounts.append(values)
        self.feed_transactions.setdefault(ref, [])
        return self.env['bank.feed.account'].create({
            'connection_id': self.connection.id,
            'provider_account_ref': ref,
            'name': values['name'],
            'journal_id': journal.id,
            'sync_start_date': sync_start_date or self.day(-60),
        })

    def add_transaction(self, ref, transaction_id, date, amount, label='/', **values):
        self.feed_transactions[ref].append({'id': transaction_id, 'date': date, 'amount': amount,
                                            'payment_ref': label, **values})

    def statement_line(self, journal, date, amount, label='/'):
        return self.env['account.bank.statement.line'].create({
            'journal_id': journal.id, 'date': date, 'amount': amount, 'payment_ref': label,
        })

    def journal_lines(self, journal):
        return self.env['account.bank.statement.line'].search([('journal_id', '=', journal.id)], order='date, id')
