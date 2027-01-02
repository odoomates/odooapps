from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import TransactionCase, new_test_user


class BotCase(TransactionCase):
    """ An account whose provider sends by itself, and takes every message. """

    NUMBER = '+32470123456'
    count = 0

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = type(cls.env['om.social.account'])

        def capabilities(accounts):
            accounts.can_send_files = accounts.can_send_batch = accounts.can_send_unattended = True

        cls.startClassPatcher(patch.object(Account, '_compute_capabilities', capabilities))
        # the scheduled action saves after each message: not in a test
        cls.startClassPatcher(patch.object(
            type(cls.env['om.whatsapp.bot.job']), '_commit', lambda job, processed=0: None))
        cls.startClassPatcher(patch.object(
            type(cls.env['ir.cron']), '_commit_progress', lambda cron, processed=0, **kwargs: float('inf')))
        cls.user = new_test_user(
            cls.env, 'bot_user',
            groups='base.group_user,base.group_partner_manager,om_whatsapp_base.group_om_whatsapp_user')
        cls.manager = new_test_user(
            cls.env, 'bot_manager', groups='base.group_user,om_whatsapp_base.group_om_whatsapp_manager')
        cls.account = cls.env['om.social.account'].create({
            'name': 'Service', 'provider': 'link', 'user_ids': [Command.set((cls.user | cls.manager).ids)]})
        cls.env['res.partner'].search([('phone_mobile_search', 'ilike', '70123456')]).phone = False
        cls.alice = cls.env['res.partner'].create(
            {'name': 'Alice', 'phone': cls.NUMBER, 'email': 'alice@example.com', 'lang': 'en_US'})
        cls.bot = cls.env['om.whatsapp.bot'].create({'name': 'Bot', 'account_ids': [Command.set(cls.account.ids)]})
        cls.end = cls._step('End', kind='end', text='Bye')
        cls.person = cls._step('Person', kind='handover', text='A colleague comes')
        cls.hours = cls._step('Hours', text='Open from 9 to 5', next_step_id=cls.end.id)
        cls.menu = cls._step('Menu', kind='menu', text='Hello {{ object.name ||| you }}!', option_ids=[
            Command.create({'name': 'Opening hours', 'words': 'hours', 'next_step_id': cls.hours.id}),
            Command.create({'name': 'A person', 'next_step_id': cls.person.id}),
        ])
        cls.bot.start_step_id = cls.menu
        cls.bot.action_enable()

    @classmethod
    def _step(cls, name, **values):
        return cls.env['om.whatsapp.bot.step'].create({'name': name, 'bot_id': cls.bot.id, **values})

    def _receive(self, text, number=NUMBER, message_id=None, account=None, run=True, incoming=None, **kwargs):
        """ A message of the customer comes in; the scheduled action runs. """
        BotCase.count += 1
        account = (account or self.account).with_context(om_bot_incoming=incoming or {})
        message = account._om_social_receive(number, text, message_id=message_id or f'in-{self.count}', **kwargs)
        if run:
            self._run()
        return message

    def _run(self):
        self.env['om.whatsapp.bot.job']._cron_run()

    def _channel(self, number=NUMBER, account=None):
        return self.env['discuss.channel'].search([
            ('om_social_account_id', '=', (account or self.account).id), ('om_social_address', '=', number)])

    def _said(self, number=NUMBER, account=None):
        """ The texts of the bot that went to the customer. """
        messages = self.env['om.whatsapp.bot.message'].search([
            ('conversation_id.channel_id', '=', self._channel(number, account).id)])
        return [message.message_id._om_social_text() for message in messages
                if message.message_id._om_social_notifications().notification_status in ('pending', 'sent')]

    def _conversation(self, number=NUMBER, account=None):
        return self.env['om.whatsapp.bot.conversation'].search(
            [('channel_id', '=', self._channel(number, account).id)], limit=1)

    def _chat(self, number=NUMBER):
        return self._channel(number)._om_bot_chat()

    def _later(self, **delta):
        """ Time passes: everything happened this much earlier. """
        delta = timedelta(**delta)
        self.env.flush_all()
        for table, columns in {
            'om_whatsapp_bot_conversation': ('create_date', 'last_date'),
            'om_whatsapp_bot_message': ('create_date', 'write_date'),
            'om_whatsapp_bot_chat': ('silent_until', 'back_date', 'code_window_start', 'code_expiry'),
        }.items():
            self.env.cr.execute('UPDATE %s SET %s' % (
                table, ', '.join(f'{column} = {column} - %(delta)s' for column in columns)), {'delta': delta})
        self.env.invalidate_all()

    @staticmethod
    def _now():
        return fields.Datetime.now()
