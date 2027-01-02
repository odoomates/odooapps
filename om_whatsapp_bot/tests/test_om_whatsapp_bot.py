import re
from datetime import date, datetime, timedelta
from unittest.mock import patch

import psycopg2

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import BinaryBytes, mute_logger

from odoo.addons.om_whatsapp_bot.models.om_whatsapp_bot_job import OmWhatsappBotMessage
from odoo.addons.om_whatsapp_bot.tools import parse_date, parse_number

from .common import BotCase

JOB_LOG = 'odoo.addons.om_whatsapp_bot.models.om_whatsapp_bot_job'


@tagged('post_install', '-at_install')
class TestTexts(TransactionCase):

    def test_numbers(self):
        for text, value in {
            '3': 3, '1200': 1200, '1,200.50': 1200.5, '1.200,50': 1200.5, '1 200,5': 1200.5,
            '1,200': 1200, '1.200': 1.2,
            '1.200.000': 1200000, '-4': -4, 'three': None, '': None, '1,2.3,4': None, '12a': None,
        }.items():
            self.assertEqual(parse_number(text), value, text)
        self.assertEqual(parse_number('1.200', '.'), 1200)

    def test_dates(self):
        today = date(2026, 12, 15)
        for text, value in {
            '2026-12-31': date(2026, 12, 31), '24/12': date(2026, 12, 24), '3.1': date(2027, 1, 3),
            '24/12/27': date(2027, 12, 24), '31/02/2027': None, 'tomorrow': None, '5': None,
        }.items():
            self.assertEqual(parse_date(text, today=today), value, text)
        self.assertEqual(parse_date('12/24', '%m/%d/%Y', today), date(2026, 12, 24))


@tagged('post_install', '-at_install')
class TestBot(BotCase):

    def test_menu(self):
        """ A menu is answered by its place, its name, its words, or by
        speaking of one choice only. """
        self._receive('Hi')
        self.assertEqual(self._said(), [
            'Hello Alice!\n\n1. Opening hours\n2. A person\n\nAnswer with the number of your choice.'])
        for answer in ('1', '1️⃣', '1.', 'opening HOURS', 'Hours!', 'what are your hours please?'):
            self._receive('menu')
            self._receive(answer)
            self.assertEqual(self._said()[-2:], ['Open from 9 to 5', 'Bye'], answer)
        self.assertEqual((self._conversation().state, self._conversation().step_id), ('done', self.end))

    def test_not_understood(self):
        """ The menu again, then a person after the wrong answers. """
        self._receive('Hi')
        self._receive('7')
        self.assertTrue(self._said()[-1].startswith('Sorry, I did not understand.\n\nHello Alice!\n\n1. Opening'))
        self._receive('blah blah')
        self.assertEqual(len(self._said()), 3)
        self._receive('blah')
        self.assertEqual((self._conversation().state, self._said()[-1]),
                         ('person', 'Thank you! A colleague will answer you here.'))
        self._receive('Hello?')
        self.assertEqual(len(self._said()), 4)

    def test_start(self):
        """ Every new conversation, the first message of the day, or the
        start words only; those work at any time. """
        self._receive('Hi')
        self._receive('1')
        self._receive('Thank you')
        self.assertEqual(len(self._said()), 3, "a conversation that just ended does not start again by itself")
        self._later(hours=13)
        self._receive('Hi')
        self.assertEqual(len(self._said()), 4)
        self._later(hours=13)
        self._receive('1')
        self.assertEqual(len(self._said()), 5, "not the answer to a menu of yesterday: the bot starts again")
        self.assertIn('Hello', self._said()[-1])
        self.bot.start_mode = 'words'
        self._later(days=2)
        self._receive('Hi')
        self.assertEqual(len(self._said()), 5)
        self._receive('MENU')
        self.assertEqual(len(self._said()), 6)
        self.bot.start_mode = 'day'
        self._receive('1')
        self._receive('Hi')
        self.assertEqual(len(self._said()), 8)
        self._later(days=1)
        self._receive('Hi')
        self.assertEqual(len(self._said()), 9)

    def test_questions(self):
        """ An answer is checked, kept, shown in the next texts as written,
        never as a placeholder, and told to the person who takes over. """
        yes = self._step('Large', kind='handover', text='Large table for [[name]]')
        no = self._step('Small', kind='end', text='[[guests]] on [[day]], [[name]]')
        check = self._step('Check', kind='condition', operator='>', value='8', next_step_id=yes.id, no_step_id=no.id)
        mail = self._step('Mail', kind='question', answer_type='email', answer_name='mail', text='Mail?',
                          next_step_id=check.id)
        day = self._step('Day', kind='question', answer_type='date', answer_name='day', text='Day?',
                         next_step_id=mail.id)
        guests = self._step('Guests', kind='question', answer_type='number', answer_name='guests', text='How many?',
                            error_text='A number please', next_step_id=day.id)
        name = self._step('Name', kind='question', answer_name='name', text='Name?', next_step_id=guests.id)
        check.question_id = guests
        self.bot.start_step_id = name
        self.assertFalse(self.bot.problems)
        self._receive('Hi')
        for answer in ('{{ object.email }} the agent', 'many', '4', '2030-12-24', 'x', 'Bob@Example.com'):
            self._receive(answer)
        self.assertEqual(self._said(), [
            'Name?', 'How many?', 'A number please', 'Day?', 'Mail?', 'Sorry, I did not understand.',
            '4 on 12/24/2030, {{ object.email }} the agent'])
        self._receive('menu')
        for answer in ('Bob', '12', '2030-12-24', 'bob@example.com'):
            self._receive(answer)
        conversation = self._conversation()
        self.assertEqual((conversation.state, self._said()[-1]), ('person', 'Large table for Bob'))
        self.assertEqual(conversation.answer_ids.mapped('value'), ['Bob', '12', '12/24/2030', 'bob@example.com'])
        note = self._channel().message_ids.filtered(lambda m: m.message_type == 'notification')[:1]
        self.assertIn('Guests: 12', note.body)
        self.assertFalse(note._om_social_notifications())

    def test_conditions(self):
        condition = self._step('If', kind='condition', next_step_id=self.hours.id, no_step_id=self.end.id,
                               condition_kind='contact', contact_domain="[('email', 'ilike', 'alice')]")
        bot = self.env['om.whatsapp.bot.try'].create({'bot_id': self.bot.id, 'partner_id': self.alice.id})
        self.assertTrue(bot._bot_condition_holds(condition))
        bot.partner_id = False
        self.assertFalse(bot._bot_condition_holds(condition))
        condition.condition_kind = 'known'
        self.assertFalse(bot._bot_condition_holds(condition))
        question = self._step('Q', kind='question', text='Q', answer_name='q', next_step_id=self.end.id)
        condition.write({'condition_kind': 'answer', 'question_id': question.id})
        for answer_type, operator, value, kept, holds in (
            ('text', '=', 'Brussels', 'BRUSSELS ', True), ('text', 'contains', 'bru', 'Brussels', True),
            ('text', '!=', 'Brussels', 'Ghent', True), ('text', '!=', 'Brussels', None, True),
            ('text', 'set', False, None, False), ('number', 'set', False, 0.0, True), ('number', '=', '0', 0.0, True),
            ('number', '<', '8', 8.0, False), ('date', '<', '2026-12-31', '2026-12-24', True),
        ):
            question.answer_type = answer_type
            condition.write({'operator': operator, 'value': value})
            self.assertEqual(condition._condition_holds(kept), holds, (answer_type, operator, value, kept))

    def test_opening_hours(self):
        """ The hours are the ones of the timezone of the bot. """
        self.bot.write({'calendar_id': self.env.ref('resource.resource_calendar_std').id, 'tz': 'Asia/Kolkata',
                        'closed_text': 'We are closed'})
        # a Tuesday: 9:30 in Kolkata, then 4:00 in UTC for both
        self.assertTrue(self.bot._is_open(datetime(2026, 12, 15, 4, 0)))
        self.bot.tz = 'UTC'
        self.assertFalse(self.bot._is_open(datetime(2026, 12, 15, 4, 0)))
        with patch.object(type(self.bot), '_is_open', lambda bot: False):
            self._receive('Hi')
            self.assertEqual(self._said()[0], 'We are closed')
            self.assertEqual(len(self._said()), 2)
            self.bot.closed_continue = False
            self._receive('menu')
            self.assertEqual((len(self._said()), self._conversation().state), (3, 'closed'))
            self._receive('Hello?')
            self.assertEqual(len(self._said()), 3, "told once, not at each message")

    def test_files(self):
        self.hours.write({'file': BinaryBytes(b'a map'), 'file_name': 'map.txt'})
        self._receive('Hi')
        self._receive('1')
        message = self._conversation().message_ids[1].message_id
        self.assertEqual((message.attachment_ids.name, bytes(message.attachment_ids.raw)), ('map.txt', b'a map'))

    # ------------------------------------------------------------
    # ONE ANSWER TO ONE MESSAGE
    # ------------------------------------------------------------

    def test_repeated(self):
        """ WhatsApp posts a message again: one answer. """
        self._receive('Hi', message_id='wamid.1')
        self._receive('Hi', message_id='wamid.1')
        self.assertEqual(len(self._said()), 1)
        # two workers at the same moment: the message is there twice, one of them reaches the bot
        Job = self.env['om.whatsapp.bot.job']
        values = {'channel_id': self._channel().id, 'text': 'menu'}
        with patch.object(type(Job), 'search_count', lambda *args, **kwargs: 0):
            Job._enqueue('race', values)
            Job._enqueue('race', values)
        self._run()
        self.assertEqual(len(self._said()), 2)

    def test_chat_changed_meanwhile(self):
        """ The database refuses a message because the bot writes in the chat
        at that moment: it is recorded again, not lost. """
        Channel, tries = type(self.env['discuss.channel']), []
        post = Channel.message_post

        def refuse_once(channel, **kwargs):
            tries.append(channel.env.cr)
            if len(tries) == 1:
                raise psycopg2.errors.SerializationFailure
            return post(channel, **kwargs)

        item = {'kind': 'message', 'id': 'busy', 'phone': self.NUMBER[1:], 'body': 'Hi'}
        with self.registry_test_mode(), patch.object(Channel, 'message_post', refuse_once):
            self.assertTrue(self.account._om_whatsapp_receive_item(item))
        self._run()
        self.assertIsNot(tries[0], tries[1], "in a transaction of its own")
        self.assertEqual(len(self._said()), 1)

    def test_in_a_row(self):
        """ Three messages in a row get one answer; a tap and the words for
        a person count all the same. """
        for text in ('Hi', 'I have a question', 'about my order'):
            self._receive(text, run=False)
        self._run()
        self.assertEqual((len(self._said()), self._conversation().wrong_count), (1, 0))
        self._receive('menu', run=False)
        self._receive('person', run=False)
        self._run()
        self.assertEqual(self._conversation().state, 'person')

    def test_interrupted(self):
        """ Odoo stopped while it sent: the message is never sent again, the
        user sees it. """
        self._receive('Hi', run=False)
        with patch.object(OmWhatsappBotMessage, '_deliver', lambda message, job: None):
            self._run()
        message = self._conversation().message_ids
        self.assertEqual((message.state, message._notification().notification_status), ('queued', 'process'))
        message.state = 'sending'
        self._run()
        self.assertEqual(self._said(), [])
        self._later(minutes=11)
        self._run()
        self.assertEqual((message.state, message._notification().notification_status), ('sent', 'exception'))

    def test_lost_answer(self):
        """ The database refuses what comes after the call of WhatsApp: the
        message went, it does not go again. """
        self._receive('Hi', run=False)
        sent = []

        def send(account, notifications):
            sent.append(notifications.om_social_address)
            raise psycopg2.errors.SerializationFailure

        Job = type(self.env['om.whatsapp.bot.job'])
        with patch.object(type(self.account), '_om_social_send', send), \
                patch.object(Job, '_rollback', lambda job: None), \
                mute_logger(JOB_LOG):
            self._run()
            self._run()
        self.assertEqual(sent, [self.NUMBER])
        self.assertEqual(self._conversation().message_ids.state, 'sent')

    def test_busy_chat(self):
        """ A chat that stays busy does not stop the others, and waits. """
        self._receive('Hi', run=False)
        self._receive('Hi', number='+32470999999', run=False)
        busy, Chat = self._channel(), type(self.env['om.whatsapp.bot.chat'])
        take = Chat._take

        def refused(chats, channel):
            if channel == busy:
                raise psycopg2.errors.SerializationFailure
            return take(chats, channel)

        Job = type(self.env['om.whatsapp.bot.job'])
        with patch.object(Chat, '_take', refused), patch.object(Job, '_rollback', lambda job: None):
            self._run()
        self.assertEqual((len(self._said('+32470999999')), self._said()), (1, []))
        self._run()
        self.assertEqual(len(self._said()), 1)

    def test_old_message(self):
        """ What comes hours late is for a person. """
        self._receive('Hi', incoming={'sent': (self._now() - timedelta(hours=2)).timestamp()})
        self.assertEqual(self._said(), [])

    def test_loop(self):
        """ Another bot answers: stopped after the messages of an hour. """
        self.bot.write({'hourly_limit': 3, 'wrong_limit': 0})
        for _count in range(10):
            self._receive('I am a bot')
        self.assertEqual((len(self._said()), self._conversation().state), (3, 'person'))
        # an endless circle that the check did not see
        self.bot.hourly_limit = 1000
        turn = self._step('Turn', text='Turn')
        turn.next_step_id = turn
        self.bot.start_step_id = turn
        self._receive('menu', number='+32470999999')
        self.assertEqual((self._conversation('+32470999999').state, len(self._said('+32470999999'))), ('person', 21))

    def test_error(self):
        """ An answer that fails is for a person; the next customer is
        answered. """
        Conversation = type(self.env['om.whatsapp.bot.conversation'])
        start, Job = Conversation._bot_start, type(self.env['om.whatsapp.bot.job'])

        def broken(conversation, *args):
            if conversation.channel_id.om_social_address == self.NUMBER:
                raise ValueError("broken")
            return start(conversation, *args)

        self._receive('Hi', run=False)
        self._receive('Hi', number='+32470999999', run=False)
        with patch.object(Conversation, '_bot_start', broken), patch.object(Job, '_rollback', lambda job: None), \
                mute_logger(JOB_LOG):
            self._run()
        self.assertEqual((self._conversation().state, self._chat().state), ('person', 'person'))
        self.assertEqual(len(self._said('+32470999999')), 1)

    # ------------------------------------------------------------
    # A PERSON WINS
    # ------------------------------------------------------------

    def test_hand_over(self):
        """ The people are told; the bot is silent until the chat is given
        back, or the time passes. """
        self.bot.handover_user_ids = self.manager
        self._receive('Hi')
        self._receive('2')
        conversation, chat = self._conversation(), self._chat()
        self.assertEqual((self._said()[-1], conversation.state, chat.state), ('A colleague comes', 'person', 'person'))
        self.assertEqual(conversation.handover_user_ids, self.manager)
        notified = self.env['mail.notification'].search([('res_partner_id', '=', self.manager.partner_id.id)])
        self.assertTrue(notified.mail_message_id.filtered(lambda m: 'needs a person' in (m.subject or '')))
        self._receive('menu')
        self.assertEqual(len(self._said()), 2, "not even its words wake it up")
        with self.assertRaises(UserError):
            chat.with_user(self.env.ref('base.user_admin')).action_give_back()
        chat.with_user(self.manager).action_give_back()
        self._receive('Hi')
        self.assertEqual(len(self._said()), 3, "given back, it answers the next message")
        self._receive('2')
        self._later(hours=23)
        self._receive('Hi')
        self.assertEqual(len(self._said()), 4)
        self._later(hours=2)
        self._receive('Hi')
        self.assertEqual(len(self._said()), 5)

    def test_until_given_back(self):
        self.bot.handover_hours = 0
        self._receive('person')
        self.assertEqual(self._conversation().state, 'person')
        self._later(days=30)
        self._receive('menu')
        self.assertEqual(len(self._said()), 1)

    def test_user_answers(self):
        """ A user writes: what the bot was about to say never goes, and the
        bot says nothing more. """
        self._receive('Hi')
        self._receive('1', run=False)
        with patch.object(OmWhatsappBotMessage, '_deliver', lambda message, job: None):
            self._run()
        self._channel().with_user(self.user).message_post(body='I am here', message_type='comment')
        messages = self._conversation().message_ids
        self.assertEqual(messages.mapped('state'), ['sent', 'canceled', 'canceled'])
        self._receive('menu')
        self.assertEqual(len(self._said()), 1)
        self.assertEqual((self._chat().state, self._chat().person_id), ('person', self.user))

    def test_user_answers_first(self):
        """ The chat a user answered before the bot knew it is theirs; the
        automatic message of a document is no answer. """
        self.bot.action_disable()
        self._receive('Hi')
        self._channel().with_user(self.user).message_post(body='Hello', message_type='comment')
        self.bot.action_enable()
        self._receive('Are you there?')
        self.assertEqual((self._said(), self._chat().state), ([], 'person'))
        bob = self.env['res.partner'].create({'name': 'Bob', 'phone': '+32470999999'})
        template = self.env['om.whatsapp.template'].create({
            'name': 'News', 'model_id': self.env['ir.model']._get_id('res.partner'),
            'body': 'Your order left'})

        def send(account, notifications):
            # as the providers do: the id WhatsApp gave it, then the status
            notifications.mail_message_id.om_social_message_id = 'out-1'
            notifications._om_social_set_status('sent')

        with patch.object(type(self.account), '_om_social_send_link', send):
            bob.with_user(self.user)._message_om_whatsapp_template(template, account=self.account)
        self._receive('Hi', number='+32470999999')
        self.assertEqual(len(self._said('+32470999999')), 1)

    def test_other_ways_of_a_person(self):
        """ From a document, and from the phone. A message of the bot that
        comes back from the phone is not one of a person. """
        self._receive('Hi')
        composer = self.env['om.whatsapp.composer'].with_user(self.user).with_context(
            active_model='res.partner', active_ids=self.alice.ids).create({
                'account_id': self.account.id, 'body': 'Hello'})
        composer.action_send()
        self.assertEqual((self._chat().state, self._conversation().state), ('person', 'person'))
        self._chat().with_user(self.user).action_give_back()
        self._receive('Hi')
        said = len(self._said())
        text = self._conversation().message_ids[-1].message_id._om_social_text()
        self.account._om_social_receive(self.NUMBER, text, message_id='echo', from_me=True)
        self._run()
        self.assertEqual(self._chat().state, 'bot')
        self.account._om_social_receive(self.NUMBER, 'I call you', message_id='phone', from_me=True)
        self._receive('1')
        self.assertEqual((self._chat().state, len(self._said())), ('person', said))

    def test_about_another_message(self):
        """ The answer to a message of a person or a document starts nothing,
        the start words do. """
        self.alice._message_om_whatsapp(
            self.account, 'Your invoice', self.NUMBER, partner=self.alice, status='pending', om_whatsapp_id='out-1')
        self._receive('Already paid', quoted_id='out-1')
        self.assertEqual(self._said(), [])
        self._receive('menu', quoted_id='out-1')
        self.assertEqual(len(self._said()), 1)

    def test_opt_out(self):
        """ The words of an opt-out are for others, and an opted-out number
        gets nothing. """
        self._receive('Hi')
        self._receive('STOP')
        self.assertEqual((len(self._said()), self._conversation().state), (1, 'stopped'))
        # another module may have put the number on the blacklist
        self.env['phone.blacklist']._remove([self.NUMBER])
        self._receive('menu')
        self.assertEqual(len(self._said()), 2)
        self.env['phone.blacklist']._add([self.NUMBER])
        self._receive('menu')
        self.assertEqual(len(self._said()), 2)
        for values in ({'start_words': 'hello, stop'}, {'handover_words': 'Unsubscribe'}):
            with self.assertRaises(ValidationError):
                self.bot.write(values)
        with self.assertRaises(ValidationError):
            self.menu.option_ids[0].name = 'Stop'

    def test_other_accounts(self):
        """ Silent on the accounts it does not answer on, on one that cannot
        send by itself, and when it is off. """
        other = self.account.copy({'name': 'Other'})
        self._receive('menu', account=other)
        self.assertFalse(self._conversation(account=other))
        self.assertFalse(self.env['om.whatsapp.bot.job'].search([]))
        with patch.object(type(self.account), 'can_send_unattended', False), self.assertRaises(ValidationError):
            self.bot._check_enabled()
        self.bot.action_disable()
        self._receive('menu')
        self.assertEqual(self._said(), [])
        self.assertFalse(self._channel()._om_bot_state())

    # ------------------------------------------------------------
    # WHO THE CUSTOMER IS
    # ------------------------------------------------------------

    def _holder(self, **values):
        return self.env['res.partner'].create({'name': 'Other', **values})

    def test_certain_partner(self):
        """ One contact has the number, or nobody is certain. """
        self._receive('Hi')
        chat = self._chat()
        self.assertEqual(chat._certain_partner(), self.alice)
        # an address of Alice with her number is Alice
        self._holder(phone=self.NUMBER, type='delivery', parent_id=self.alice.id)
        self.assertEqual(chat._certain_partner(), self.alice)
        for values in (
            {'phone': self.NUMBER},
            {'phone': '0032 470 12 34 56'},
            # no country: Odoo cannot tell whose number it is
            {'phone': '0470 12 34 56', 'country_id': False},
            # a colleague of Alice is somebody else
            {'phone': self.NUMBER, 'type': 'contact', 'parent_id': self.alice.id},
            {'phone': self.NUMBER, 'company_id': self.env['res.company'].create({'name': 'Other'}).id},
        ):
            other = self._holder(**values)
            if not other.phone_sanitized or other.phone_sanitized == self.NUMBER:
                self.assertFalse(chat._certain_partner(), values)
            other.unlink()
        self.assertEqual(chat._certain_partner(), self.alice)
        # the only one with the number, but a contact of another company
        self.alice.company_id = self.env['res.company'].create({'name': 'Elsewhere'})
        self.assertFalse(chat._certain_partner())
        self.alice.company_id = self.account.company_id
        self.assertEqual(chat._certain_partner(), self.alice)
        # a user linked the chat to somebody else
        self._channel().om_social_partner_id = self._holder()
        self.assertFalse(chat._certain_partner())

    def test_uncertain_texts(self):
        """ Two contacts with the number: the name of none is told, and no
        template about one of them goes. """
        self._holder(phone=self.NUMBER)
        template = self.env['om.whatsapp.template'].create({
            'name': 'Card', 'model_id': self.env['ir.model']._get_id('res.partner'),
            'body': 'Card of {{ object.name }}'})
        self.bot.start_step_id = self._step('Card', kind='template', template_id=template.id, next_step_id=self.menu.id)
        self._receive('Hi')
        self.assertEqual(len(self._said()), 1)
        self.assertIn('Hello you!', self._said()[0])
        self.assertFalse(self._conversation().partner_id)

    def test_template(self):
        template = self.env['om.whatsapp.template'].create({
            'name': 'Card', 'model_id': self.env['ir.model']._get_id('res.partner'),
            'body': 'Card of {{ object.name }}'})
        self.bot.start_step_id = self._step('Card', kind='template', template_id=template.id, next_step_id=self.end.id)
        self._receive('Hi')
        self.assertEqual(self._said(), ['Card of Alice', 'Bye'])

    def _code(self):
        mail = self.env['mail.mail'].search([], order='id desc', limit=1)
        return mail.email_to, re.search(r'\b(\d{6})\b', mail.body_html).group(1)

    def test_code(self):
        """ The code goes to the address of the contact only, works once, and
        the bot never says whether an address is right. """
        mails = self.env['mail.mail'].search_count([])
        self.bot.identity_check = 'number_code'
        bob = self._holder(name='Bob', phone=self.NUMBER, email='bob@example.com')
        # a contact, without this number
        self._holder(name='Carol', phone='+32470888888', email='carol@example.com')
        step = self._step('Documents', kind='document', next_step_id=self.end.id)
        self._receive('Hi')
        conversation = self._conversation()
        self.assertTrue(conversation._bot_identify(step))
        conversation.step_id = step
        self.assertFalse(conversation._bot_identity_answer('carol@example.com'))
        wrong = self._conversation().message_ids[-1].text
        self.assertEqual(self.env['mail.mail'].search_count([]), mails)
        self.assertFalse(conversation._bot_identity_answer('Bob@example.com'))
        self.assertEqual(conversation.message_ids[-1].text, wrong)
        email, code = self._code()
        self.assertEqual(email, 'bob@example.com')
        self.assertFalse(conversation._bot_identity_answer('000000' if code != '000000' else '111111'))
        self.assertFalse(conversation._bot_partner())
        self.assertTrue(conversation._bot_identity_answer(f'{code[:3]} {code[3:]}'))
        self.assertEqual(conversation._bot_partner(), bob)
        self.assertFalse(self._chat()._code_check(code), "a code works once")
        # the number is not theirs any more
        bob.phone = '+32470999999'
        self.assertFalse(conversation._bot_partner())

    def test_code_guessing(self):
        """ Five codes in an hour, whatever the conversation, then a person. """
        self.bot.identity_check = 'code'
        step = self._step('Documents', kind='document', next_step_id=self.end.id)
        self._receive('Hi')
        conversation = self._conversation()
        self.assertFalse(conversation._bot_partner(), "the number is not enough")
        conversation._bot_identify(step)
        conversation.step_id = step
        conversation._bot_identity_answer('alice@example.com')
        _email, code = self._code()
        guess = '000000' if code != '000000' else '111111'
        for _count in range(5):
            self.assertFalse(conversation._bot_identity_answer(guess))
        self.assertEqual(conversation.state, 'person')
        self._chat()._give_back()
        self._receive('menu')
        self.assertFalse(self._conversation()._bot_identify(step))
        self.assertEqual(self._conversation().state, 'person')

    def test_code_expired(self):
        self.bot.identity_check = 'code'
        self._receive('Hi')
        self._chat()._code_send(self.alice)
        self._later(minutes=16)
        self.assertFalse(self._chat()._code_check(self._code()[1]))

    # ------------------------------------------------------------
    # MAKING A BOT
    # ------------------------------------------------------------

    def test_check(self):
        bot = self.env['om.whatsapp.bot'].create({'name': 'New'})
        self.assertIn('no step', bot.problems)
        with self.assertRaises(UserError):
            bot.action_enable()
        Step = self.env['om.whatsapp.bot.step']
        first = Step.create({'name': 'First', 'bot_id': bot.id, 'text': 'Hello'})
        self.assertIn('First: it leads nowhere', bot.problems)
        second = Step.create({'name': 'Second', 'bot_id': bot.id, 'text': 'Again', 'next_step_id': first.id})
        first.next_step_id = second
        bot.invalidate_recordset()
        self.assertIn('First > Second: the bot would go round for ever', bot.problems)
        alone = Step.create({'name': 'Alone', 'bot_id': bot.id, 'kind': 'end'})
        second.write({'kind': 'question', 'answer_name': 'again'})
        bot.invalidate_recordset()
        self.assertFalse(bot.problems, "a question waits for the customer")
        self.assertIn('Alone: no step leads to it', bot.warnings)
        alone.write({'kind': 'condition', 'question_id': second.id, 'next_step_id': first.id, 'no_step_id': first.id,
                     'value': 'x'})
        second.answer_type = 'number'
        bot.invalidate_recordset()
        self.assertIn('the value does not fit', bot.problems)
        self.bot.handover_user_ids = self.env.ref('base.user_admin')
        self.assertIn('cannot answer from Service', self.bot.problems)

    def test_limits_of_whatsapp(self):
        for values in (
            {'option_ids': [Command.create({'name': 'Third'}), Command.create({'name': 'Fourth'})]},
            {'option_ids': [Command.create({'name': 'x' * 21})]},
            {'option_ids': [Command.create({'name': 'A PERSON'})]},
            {'option_ids': [Command.create({'name': '3'})]},
            {'text': 'x' * 1025},
        ):
            with self.assertRaises(ValidationError):
                self.menu.write(values)
        self.menu.write({'menu_kind': 'list', 'option_ids': [
            Command.create({'name': f'Choice {i}'}) for i in range(8)]})
        with self.assertRaises(ValidationError):
            self.menu.option_ids = [Command.create({'name': 'Eleventh'})]
        other = self.bot.copy()
        with self.assertRaises(ValidationError):
            self.hours.next_step_id = other.step_ids[0]

    def test_copy(self):
        copy = self.bot.copy()
        self.assertEqual((copy.name, copy.enabled, copy.account_ids),
                         ('Bot (copy)', False, self.env['om.social.account']))
        self.assertEqual(copy.step_ids.mapped('name'), self.bot.step_ids.mapped('name'))
        self.assertFalse(copy.step_ids & self.bot.step_ids)
        self.assertEqual(copy.start_step_id.name, 'Menu')
        self.assertFalse(copy.problems)
        self.assertEqual(copy.step_ids._next_steps() - copy.step_ids, self.env['om.whatsapp.bot.step'])
        self.assertEqual(copy.start_step_id.option_ids.next_step_id.mapped('name'), ['Hours', 'Person'])

    def test_try(self):
        """ Nothing is sent, kept nor told while a user tries the bot. """
        counted = ('mail.message', 'mail.notification', 'om.whatsapp.bot.conversation', 'om.whatsapp.bot.job')
        before = [self.env[model].search_count([]) for model in counted]
        bot = self.bot.with_user(self.manager)
        chat = self.env['om.whatsapp.bot.try'].with_user(self.manager).browse(bot.action_try()['res_id'])
        chat.message = 'Hi'
        chat.action_send()
        self.assertIn('Hello you!', chat.transcript)
        chat.choice_ids[1].action_choose()
        self.assertIn('Handed over to', chat.transcript)
        self.assertEqual(chat.state, 'person')
        chat.partner_id = self.alice
        chat.action_restart()
        self.assertIn('Hello Alice!', chat.transcript)
        self.assertEqual([self.env[model].search_count([]) for model in counted], before)
        with self.assertRaises(AccessError):
            self.bot.with_user(self.user).action_try()

    def test_rights(self):
        """ Users see the conversations of their accounts; placeholders that
        run code are for the template editors only. """
        self._receive('Hi')
        outsider = new_test_user(
            self.env, 'bot_outsider', groups='base.group_user,om_whatsapp_base.group_om_whatsapp_user')
        for record in (self._conversation(), self._chat(), self._conversation().answer_ids):
            self.assertEqual(record.with_user(self.user).has_access('read'), True)
            self.assertEqual(record.with_user(outsider).has_access('read'), not record)
        with self.assertRaises(AccessError):
            self.menu.with_user(self.user).text = 'Hello'
        self.env['ir.config_parameter'].sudo().set_bool('mail.restrict.template.rendering', True)
        self.env.ref('base.group_user').implied_ids -= self.env.ref('mail.group_mail_template_editor')
        self.env.invalidate_all()
        self.menu.with_user(self.manager).text = 'Hello {{ object.name }}'
        with self.assertRaises(AccessError):
            self.menu.with_user(self.manager).text = '{{ object.env["res.users"].search([]).mapped("login") }}'

    def test_statistics(self):
        self._receive('Hi')
        self._later(hours=13)
        self._run()
        conversation = self._conversation()
        self.assertEqual((conversation.state, conversation.step_id, conversation.in_count), ('left', self.menu, 1))
        self.assertEqual(self.bot.conversation_count, 1)
        self.assertTrue(conversation.create_date < fields.Datetime.now())
