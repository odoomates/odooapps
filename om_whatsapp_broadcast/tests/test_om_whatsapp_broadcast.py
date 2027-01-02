from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import file_open, html2plaintext

from odoo.addons.om_whatsapp.tests.fake_meta import APP_ID, APP_SECRET, PHONE_ID, TOKEN, WABA_ID, fake_meta
from odoo.addons.om_whatsapp.tools import MetaApi, MetaApiError


class Crash(BaseException):
    """ The server is killed: nothing of Odoo catches it. """


class BroadcastCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env.registry['om.social.account']

        def commit(account, processed=0, remaining=1):
            # the transaction of a test is never committed: saved means flushed here
            account.env.flush_all()
            return float('inf')

        cls.startClassPatcher(patch.object(Account, '_om_broadcast_commit', commit))
        groups = 'base.group_user,base.group_partner_manager,'
        cls.user = new_test_user(
            cls.env, 'wa_broadcast_user', groups=groups + 'om_whatsapp_broadcast.group_om_whatsapp_broadcast_user')
        cls.manager = new_test_user(
            cls.env, 'wa_broadcast_manager', groups=groups + 'om_whatsapp_base.group_om_whatsapp_manager')
        cls.account = cls.env['om.social.account'].create({
            'name': 'Meta', 'provider': 'meta', 'user_ids': [Command.set((cls.user | cls.manager).ids)],
            'meta_app_id': APP_ID, 'meta_app_secret': APP_SECRET, 'meta_access_token': TOKEN,
            'meta_waba_id': WABA_ID, 'meta_phone_number_id': PHONE_ID, 'meta_state': 'connected',
            'meta_messaging_limit': 'TIER_1K',
        })
        cls.template = cls._make_template()
        cls.partners = cls.env['res.partner'].create(
            [{'name': f'Customer {index}', 'phone': f'+3247012345{index}'} for index in range(5)])
        cls.recipients = cls.env['om.whatsapp.broadcast.list'].create(
            {'name': 'Customers', 'partner_ids': [Command.set(cls.partners.ids)]})

    @classmethod
    def _make_template(cls, **values):
        meta = {'meta_status': 'APPROVED', 'meta_template_id': values.pop('meta_template_id', 'tpl-1'),
                'meta_waba_id': WABA_ID}
        template = cls.env['om.whatsapp.template'].create({
            'name': 'Sale', 'model_id': cls.env['ir.model']._get_id('res.partner'), 'account_id': cls.account.id,
            'body': 'Hello {{ object.name }}, 20% off today.', 'meta_category': 'MARKETING', **values})
        template.with_context(om_whatsapp_meta_sync=True).write(meta)
        return template

    def _broadcast(self, launch=True, **values):
        broadcast = self.env['om.whatsapp.broadcast'].with_user(self.user).create({
            'name': 'Winter', 'account_id': self.account.id, 'template_id': self.template.id,
            'list_ids': [Command.set(self.recipients.ids)], **values})
        if launch:
            broadcast._launch()
        return broadcast

    def _cron(self):
        self.env['om.whatsapp.broadcast']._cron_send()

    @staticmethod
    def _numbers(meta):
        return [message['to'] for message in meta.sent]

    def _receive(self, text, number='32470123450', message_id='wamid.in1', quoted=False):
        message = {'from': number, 'id': message_id, 'type': 'text', 'text': {'body': text}}
        if quoted:
            message['context'] = {'id': quoted}
        self.account._meta_process_webhook('messages', {
            'contacts': [{'wa_id': number, 'profile': {'name': 'Customer'}}], 'messages': [message]})

    def _status(self, recipient, status, **values):
        self.account._meta_process_webhook('messages', {'statuses': [
            {'id': recipient.message_id, 'status': status, 'recipient_id': recipient.number.lstrip('+'), **values}]})


@tagged('post_install', '-at_install')
class TestBroadcastOnce(BroadcastCase):
    """ Nobody gets a broadcast twice. """

    def test_send(self):
        broadcast = self._broadcast()
        with fake_meta() as meta:
            self._cron()
            self._cron()
        self.assertEqual(sorted(self._numbers(meta)), [f'3247012345{index}' for index in range(5)])
        self.assertEqual(broadcast.state, 'done')
        self.assertEqual((broadcast.sent_count, broadcast.queued_count), (5, 0))
        first = broadcast.recipient_ids[0]
        self.assertEqual((first.body, first.attempt), ('Hello Customer 0, 20% off today.', 1))
        self.assertEqual(meta.sent[0]['template'], {
            'name': 'sale', 'language': {'code': 'en_US'},
            'components': [{'type': 'body', 'parameters': [{'type': 'text', 'text': 'Customer 0'}]}]})
        self.assertEqual(meta.sent[0]['biz_opaque_callback_data'], first._reference())
        with self.assertRaises(UserError):
            broadcast._launch()

    def test_same_number(self):
        self.recipients.partner_ids |= self.env['res.partner'].create({'name': 'Same', 'phone': '0032 470 12 34 50'})
        broadcast = self._broadcast(use_filter=True, domain=str([('id', 'in', self.partners.ids)]))
        with fake_meta() as meta:
            self._cron()
        self.assertEqual(len(self._numbers(meta)), 5)
        self.assertEqual(len(set(self._numbers(meta))), 5)
        self.assertEqual(broadcast.recipient_ids.filtered('skip_reason').mapped('skip_reason'), ['duplicate'])

    def test_crash(self):
        """ Odoo is killed while Meta answers: the message may have gone out,
        and never goes again. """
        broadcast = self._broadcast()
        with fake_meta() as meta:
            send = MetaApi.send_message

            def killed(api, *args):
                send(api, *args)
                if len(meta.sent) == 2:
                    # what is in the database at this moment survives
                    self.env.cr.execute("SELECT state FROM om_whatsapp_broadcast_recipient WHERE id = %s",
                                        [broadcast.recipient_ids[1].id])
                    self.assertEqual(self.env.cr.fetchone()[0], 'sending')
                    raise Crash

            # not assertRaises: it takes back what was saved before the crash
            crashed = False
            with patch.object(MetaApi, 'send_message', killed):
                try:
                    self._cron()
                except Crash:
                    crashed = True
            self.assertTrue(crashed)
            self._cron()
            self.assertEqual(len(meta.sent), 5)
            self.assertEqual(len(set(self._numbers(meta))), 5)
            cut = broadcast.sudo().recipient_ids.filtered(lambda r: r.state == 'sending')
            self.assertEqual((len(cut), broadcast.state), (1, 'running'))
            cut.send_date -= timedelta(hours=1)
            self._cron()
            self.assertEqual((cut.state, cut.uncertain, broadcast.state), ('failed', True, 'done'))
            with self.assertRaises(UserError):
                broadcast.action_retry_failed()
            self._cron()
            self.assertEqual(len(meta.sent), 5)
            # Meta tells it arrived, though its id was never received
            self.account._meta_process_webhook('messages', {'statuses': [{
                'id': 'wamid.lost', 'status': 'delivered', 'biz_opaque_callback_data': cut._reference()}]})
        self.assertEqual((cut.state, cut.uncertain, cut.message_id), ('delivered', False, 'wamid.lost'))

    def test_two_workers(self):
        """ A second worker runs during each call to Meta of the first. """
        self._broadcast()
        with fake_meta() as meta:
            send, depth = MetaApi.send_message, []

            def during(api, *args):
                if len(depth) < 3:
                    depth.append(1)
                    self._cron()
                return send(api, *args)

            with patch.object(MetaApi, 'send_message', during):
                self._cron()
        self.assertEqual(len(depth), 3)
        self.assertEqual(sorted(self._numbers(meta)), [f'3247012345{index}' for index in range(5)])

    def test_pause_resume_cancel(self):
        broadcast = self._broadcast()
        with fake_meta() as meta:
            send = MetaApi.send_message

            def pausing(api, *args):
                if len(meta.sent) == 1:
                    broadcast.action_pause()
                return send(api, *args)

            with patch.object(MetaApi, 'send_message', pausing):
                self._cron()
            self.assertEqual((len(meta.sent), broadcast.state), (2, 'paused'))
            self._cron()
            self.assertEqual(len(meta.sent), 2)
            broadcast.action_resume()
            def cancelling(api, *args):
                broadcast.action_cancel()
                return send(api, *args)

            with patch.object(MetaApi, 'send_message', cancelling):
                self._cron()
            self._cron()
        self.assertEqual(len(set(self._numbers(meta))), 3)
        self.assertEqual(len(meta.sent), 3)
        self.assertEqual(broadcast.recipient_ids.mapped('state'), ['sent'] * 3 + ['canceled'] * 2)

    def test_timeout(self):
        """ Meta did not answer: not sent again, and the account waits. """
        broadcast = self._broadcast()
        with fake_meta() as meta:
            meta.fail_send = ('Meta could not be reached (ReadTimeout).',)
            self._cron()
            self.assertEqual(broadcast.recipient_ids.mapped('state'), ['failed'] + ['queued'] * 4)
            self.assertTrue(broadcast.recipient_ids[0].uncertain)
            self.assertIn('Meta could not be reached', broadcast.waiting_reason)
            meta.fail_send = None
            self._cron()
            self.assertFalse(meta.sent)
            self.account.om_broadcast_hold_until -= timedelta(hours=1)
            self._cron()
        self.assertEqual(self._numbers(meta), [f'3247012345{index}' for index in range(1, 5)])
        self.assertFalse(self.account.om_broadcast_held)
        self.assertEqual(self.account.om_broadcast_hold_count, 0)

    def test_retry_failed(self):
        broadcast = self._broadcast()
        with fake_meta() as meta:
            meta.fail_send = ('Too many messages to this customer', 131056)
            self._cron()
            self.assertEqual((broadcast.state, broadcast.failed_count), ('done', 5))
            meta.fail_send = None
            self._cron()
            self.assertFalse(meta.sent)
            broadcast.recipient_ids[0].with_user(self.user).action_retry()
            self._cron()
            self.assertEqual(self._numbers(meta), ['32470123450'])
            # a failure told by Meta later can be sent again by hand too, the others stay
            self._status(broadcast.recipient_ids[0], 'failed', errors=[{'code': 131026, 'message': 'Undeliverable'}])
            self.assertEqual(broadcast.recipient_ids[0].failure_reason, 'Undeliverable')
            broadcast.action_retry_failed()
            first = broadcast.recipient_ids[0]
            # the first try arrived in the meantime: it does not go again
            self.account._meta_process_webhook('messages', {'statuses': [{
                'id': 'wamid.1', 'status': 'delivered', 'biz_opaque_callback_data': f'om_broadcast:{first.id}:2'}]})
            self._cron()
        self.assertEqual(self._numbers(meta), [f'3247012345{index}' for index in range(5)])
        self.assertEqual((first.state, broadcast.state), ('delivered', 'done'))


@tagged('post_install', '-at_install')
class TestBroadcastOptout(BroadcastCase):
    """ Nobody who opted out gets a broadcast. """

    def test_before_and_during(self):
        self.env['phone.blacklist'].create({'number': '+32470123450'})
        broadcast = self._broadcast()
        with fake_meta() as meta:
            send = MetaApi.send_message

            def stop(api, *args):
                # the last contact writes STOP while the broadcast goes out
                if not meta.sent:
                    self._receive('Stop!', number='32470123454')
                return send(api, *args)

            with patch.object(MetaApi, 'send_message', stop):
                self._cron()
        self.assertEqual(self._numbers(meta), ['32470123451', '32470123452', '32470123453'])
        skipped = broadcast.recipient_ids.filtered(lambda r: r.state == 'skipped')
        self.assertEqual(skipped.mapped('number'), ['+32470123450', '+32470123454'])
        self.assertEqual(set(skipped.mapped('skip_reason')), {'optout'})

    def test_stop(self):
        broadcast = self._broadcast()
        with fake_meta() as meta:
            self._cron()
            meta.sent.clear()
            self._receive('Please do not stop')
            self.assertFalse(self.env['phone.blacklist'].search([('number', '=', '+32470123450')]))
            self._receive(' ARRÊT. ', message_id='wamid.in2')
            self.assertTrue(self.env['phone.blacklist'].search([('number', '=', '+32470123450')]))
            self.assertEqual(broadcast.optout_count, 1)
            self._receive('stop', message_id='wamid.in3')
            self._receive('stop', message_id='wamid.in3')
            self.account._cron_meta_send_queue()
            # told once
            self.assertEqual([message['text']['body'] for message in meta.sent],
                             [self.account.om_broadcast_optout_reply])
            meta.sent.clear()
            self._broadcast()
            self._cron()
        self.assertNotIn('32470123450', self._numbers(meta))
        self.assertEqual(len(meta.sent), 4)

    def test_stop_from_other_digits(self):
        """ WhatsApp writes some numbers otherwise than the contact has them. """
        broadcast = self._broadcast()
        with fake_meta():
            self._cron()
            self._status(broadcast.recipient_ids[0], 'delivered', recipient_id='32499000000')
            self._receive('STOP', number='32499000000')
        self.assertTrue(self.env['phone.blacklist'].search([('number', '=', '+32470123450')]))

    def test_marketing_from_documents(self):
        """ A marketing template from a contact skips them too, whatever the
        user asked; a message about a document goes as before. """
        self.env['phone.blacklist'].create({'number': '+32470123450'})
        utility = self._make_template(name='Order', meta_category='UTILITY', meta_template_id='tpl-2')
        with fake_meta() as meta:
            def send(template):
                self.env['om.whatsapp.composer'].with_user(self.manager).with_context(
                    active_model='res.partner', active_ids=self.partners[0].ids, active_id=self.partners[0].id,
                ).create({'account_id': self.account.id, 'template_id': template.id, 'use_exclusion_list': False},
                         ).action_send()

            with self.assertRaisesRegex(UserError, 'opted out'):
                send(self.template)
            send(utility)
            self.assertEqual([message['template']['name'] for message in meta.sent], ['order'])
            # queued before they opted out
            message = self.partners[0]._message_om_whatsapp(
                self.account, 'Sale', '+32470123450', partner=self.partners[0],
                om_whatsapp_template_id=self.template.id)
            self.account._cron_meta_send_queue()
        self.assertEqual(len(meta.sent), 1)
        self.assertEqual(message.om_social_status, 'failed')

    def test_meta_optout(self):
        """ The customer stopped the offers in WhatsApp itself. """
        broadcast = self._broadcast()
        with fake_meta() as meta:
            meta.fail_send = ('The customer stopped marketing messages', 131050)
            self._cron()
        self.assertEqual(set(broadcast.recipient_ids.mapped('skip_reason')), {'optout'})
        self.assertEqual(broadcast.failed_count, 0)


@tagged('post_install', '-at_install')
class TestBroadcast(BroadcastCase):

    def test_left_out(self):
        self.recipients.partner_ids |= self.env['res.partner'].create([
            {'name': 'None'}, {'name': 'Wrong', 'phone': '12'},
            {'name': 'Opted in', 'phone': '+32470999999', 'om_whatsapp_optin_date': '2026-01-01'}])
        self.env['phone.blacklist'].create({'number': '+32470123450'})
        broadcast = self._broadcast(launch=False)
        wizard = self.env['om.whatsapp.broadcast.launch'].with_user(self.user).create({'broadcast_id': broadcast.id})
        self.assertEqual((wizard.ready_count, wizard.no_number_count, wizard.invalid_count, wizard.optout_count,
                          wizard.no_optin_count), (5, 1, 1, 1, 4))
        self.assertIn('Customer 0', html2plaintext(broadcast.preview))

    def test_schedule(self):
        broadcast = self._broadcast(launch=False)
        wizard = self.env['om.whatsapp.broadcast.launch'].with_user(self.user).create(
            {'broadcast_id': broadcast.id, 'when': 'later', 'date': fields.Datetime.now() + timedelta(days=1)})
        wizard.action_launch()
        with fake_meta() as meta:
            self._cron()
            self.assertEqual((broadcast.state, len(meta.sent)), ('scheduled', 0))
            with self.assertRaises(UserError):
                broadcast.template_id = self._make_template(name='Other', meta_template_id='tpl-9')
            # a contact added meanwhile gets it
            self.recipients.partner_ids |= self.env['res.partner'].create({'name': 'New', 'phone': '+32470999999'})
            broadcast.sudo().schedule_date = fields.Datetime.now()
            self._cron()
        self.assertEqual((broadcast.state, len(meta.sent)), ('done', 6))

    def test_unofficial(self):
        link = self.env['om.social.account'].create(
            {'name': 'Link', 'provider': 'link', 'user_ids': [Command.set(self.user.ids)]})
        with self.assertRaisesRegex(ValidationError, 'WhatsApp blocks the numbers'):
            self._broadcast(launch=False, account_id=link.id)

    def test_template_not_approved(self):
        broadcast = self._broadcast(launch=False)
        self.template.body = 'Changed {{ object.name }} text.'
        with self.assertRaisesRegex(UserError, 'not approved'):
            broadcast._launch()
        self.template.with_context(om_whatsapp_meta_sync=True).write(
            {'meta_status': 'APPROVED', 'body': "Hello {{ '1' }}, welcome."})
        with self.assertRaisesRegex(UserError, 'set a field'):
            broadcast._launch()

    def test_template_changed_after_launch(self):
        """ Changed in Odoo, the template is to approve again: the broadcast
        stops at once with the reason, and goes on once it is approved. """
        scheduled = self._broadcast(launch=False)
        scheduled._launch(fields.Datetime.now() + timedelta(days=1))
        running = self._broadcast()
        with fake_meta() as meta:
            send = MetaApi.send_message

            def changing(api, *args):
                if len(meta.sent) == 1:
                    self.template.body = 'Hello {{ object.name }}, 30% off today.'
                return send(api, *args)

            with patch.object(MetaApi, 'send_message', changing):
                self._cron()
            self.assertEqual(self.template.meta_status, 'draft')
            self.assertEqual(len(meta.sent), 2)
            for broadcast in scheduled, running:
                self.assertEqual(broadcast.state, 'paused')
                self.assertIn('not approved by Meta', broadcast.pause_reason)
                self.assertIn('submit it again', broadcast.pause_reason)
                with self.assertRaisesRegex(UserError, 'not approved'):
                    broadcast.action_resume()
            self.template.with_context(om_whatsapp_meta_sync=True).meta_status = 'APPROVED'
            running.action_resume()
            scheduled.action_resume()
            self._cron()
        self.assertEqual((running.state, scheduled.state, len(meta.sent)), ('done', 'scheduled', 5))
        self.assertEqual(len(set(self._numbers(meta))), 5)

    def test_neutralize(self):
        broadcast = self._broadcast()
        with file_open('om_whatsapp_broadcast/data/neutralize.sql') as script:
            self.env.flush_all()
            self.env.cr.execute(script.read())
            self.env.invalidate_all()
        self.assertEqual(broadcast.state, 'paused')

    def test_template_paused_by_meta(self):
        broadcast = self._broadcast()
        with fake_meta() as meta:
            meta.fail_send = ('Template is paused', 132015)
            self._cron()
            self.assertEqual((broadcast.state, broadcast.queued_count), ('paused', 5))
            self.assertIn('Template is paused', broadcast.pause_reason)

    def test_language(self):
        self.env['res.lang']._activate_lang('fr_BE')
        self._make_template(name='Sale FR', meta_name='sale', meta_language='fr', meta_template_id='tpl-fr',
                            body='Bonjour {{ object.name }}, -20% ce jour.')
        self.partners[1].lang = 'fr_BE'
        self._broadcast()
        with fake_meta() as meta:
            self._cron()
        self.assertEqual([message['template']['language']['code'] for message in meta.sent[:3]],
                         ['en_US', 'fr', 'en_US'])

    def test_daily_limit(self):
        self.account.om_broadcast_daily_limit = 3
        broadcast = self._broadcast()
        with fake_meta() as meta:
            self._cron()
            self.assertEqual(len(meta.sent), 3)
            self.assertIn('the limit of this number is 3', broadcast.waiting_reason)
            self._cron()
            self.assertEqual(len(meta.sent), 3)
            for recipient in broadcast.sudo().recipient_ids.filtered('send_date'):
                recipient.send_date -= timedelta(hours=25)
            self.account.om_broadcast_hold_until -= timedelta(hours=25)
            self._cron()
        self.assertEqual((len(meta.sent), broadcast.state), (5, 'done'))

    def test_limit_tiers(self):
        self.account.om_broadcast_daily_limit = 0
        for tier, limit in (('TIER_250', 250), ('TIER_2K', 2000), ('TIER_UNLIMITED', None), (False, 250)):
            self.account.meta_messaging_limit = tier
            self.assertEqual(self.account._om_broadcast_limit(), limit)

    def test_account_stopped(self):
        """ Meta refuses for the quality: the whole account stops until a
        WhatsApp manager resumes it. """
        broadcast, other = self._broadcast(), self._broadcast(name='Other')
        with fake_meta() as meta:
            meta.fail_send = ('Spam rate limit hit', 131048)
            self._cron()
            meta.fail_send = None
            self._cron()
            self.assertFalse(meta.sent)
            for one in broadcast, other:
                self.assertEqual((one.state, one.queued_count), ('running', 5))
                self.assertIn('Spam rate limit hit', one.waiting_reason)
            with self.assertRaises(AccessError):
                broadcast.action_resume_account()
            broadcast.with_user(self.manager).action_resume_account()
            self._cron()
        self.assertEqual(len(meta.sent), 10)

    def test_stopped_by_webhook(self):
        broadcast = self._broadcast()
        with fake_meta() as meta:
            self.account._meta_process_webhook('phone_number_quality_update', {'event': 'FLAGGED'})
            self._cron()
        self.assertFalse(meta.sent)
        self.assertIn('quality', broadcast.waiting_reason)

    def test_limit_then_a_person(self):
        """ Meta's rate limit waits longer each time, then asks for a look. """
        self._broadcast()
        with fake_meta() as meta:
            meta.fail_send = ('Rate limit hit', 130429)
            for _index in range(3):
                self._cron()
                self.assertTrue(self.account.om_broadcast_hold_until)
                self.account.om_broadcast_hold_until -= timedelta(hours=2)
            self._cron()
        self.assertTrue(self.account.om_broadcast_held)
        self.assertFalse(self.account.om_broadcast_hold_until)

    def test_failures_in_a_row(self):
        self.recipients.partner_ids |= self.env['res.partner'].create(
            [{'name': f'More {index}', 'phone': f'+324709999{index:02}'} for index in range(20)])
        broadcast = self._broadcast()
        with fake_meta() as meta:
            meta.fail_send = ('Invalid parameter', 100)
            self._cron()
            self.assertEqual((broadcast.state, broadcast.failed_count, broadcast.queued_count), ('paused', 20, 5))
            broadcast.action_resume()
            meta.fail_send = None
            self._cron()
        self.assertEqual((broadcast.state, len(meta.sent)), ('done', 5))

    def test_status_and_reply(self):
        """ The conversation starts with the broadcast message, then the
        answer; not before, and not on the document of another message. """
        self.account.reply_days = 7
        invoice = self.env['res.partner'].create({'name': 'A document'})
        invoice._message_om_whatsapp(self.account, 'Your invoice', '+32470123450', partner=self.partners[0],
                                     status='sent').date -= timedelta(days=1)
        broadcast = self._broadcast()
        with fake_meta():
            self._cron()
            first, second = broadcast.recipient_ids[:2]
            Channel = self.env['discuss.channel']
            domain = [('om_social_account_id', '=', self.account.id)]
            self.assertFalse(Channel.search(domain))
            self._status(first, 'read')
            self._status(first, 'delivered')
            self._status(second, 'delivered')
            self.assertEqual((first.state, second.state), ('read', 'delivered'))
            self._receive('How much is it?')
            self._receive('Hello?', message_id='wamid.in2')
            self._receive('Me too', number='32470123451', message_id='wamid.in3', quoted=second.message_id)
        channel = Channel.search([*domain, ('om_social_address', '=', '+32470123450')])
        messages = channel.message_ids.filtered(lambda m: m.message_type == 'om_social').sorted('id')
        self.assertEqual([message._om_social_text() for message in messages],
                         ['Hello Customer 0, 20% off today.', 'How much is it?', 'Hello?'])
        self.assertEqual(messages[0].om_social_status, 'read')
        self.assertEqual(len(invoice.message_ids.filtered(lambda m: m.message_type == 'om_social')), 1)
        quoting = Channel.search([*domain, ('om_social_address', '=', '+32470123451')]).message_ids.sorted('id')[-1]
        self.assertEqual(quoting.parent_id.om_social_message_id, second.message_id)
        self.assertEqual((broadcast.delivered_count, broadcast.read_count, broadcast.replied_count), (2, 1, 2))

    def test_access(self):
        broadcast = self._broadcast(launch=False)
        with self.assertRaises(AccessError):
            broadcast.state = 'running'
        outsider = new_test_user(self.env, 'wa_outsider', groups='om_whatsapp_base.group_om_whatsapp_user')
        colleague = new_test_user(
            self.env, 'wa_colleague', groups='om_whatsapp_broadcast.group_om_whatsapp_broadcast_user')
        for user in outsider, colleague:
            with self.assertRaises(AccessError):
                broadcast.with_user(user).read(['name'])
        broadcast._launch()
        with fake_meta():
            self._cron()
        recipient = broadcast.recipient_ids[0]
        with self.assertRaises(AccessError):
            recipient.with_user(self.user).state = 'queued'
        with self.assertRaises(AccessError):
            recipient.with_user(colleague).read(['number'])
        with self.assertRaises(UserError):
            broadcast.unlink()

    def test_companies(self):
        """ The filter never reaches the contacts of another company. """
        other = self.env['res.company'].create({'name': 'Other'})
        stranger = self.env['res.partner'].create(
            {'name': 'Stranger', 'phone': '+32470888888', 'company_id': other.id})
        domain = [('phone', '!=', False), ('id', '>=', self.partners[0].id)]
        broadcast = self._broadcast(use_filter=True, domain=str(domain))
        with fake_meta() as meta:
            self._cron()
        self.assertNotIn(stranger, broadcast.recipient_ids.partner_id)
        self.assertNotIn('32470888888', self._numbers(meta))

    def test_filter_not_used_is_nobody(self):
        broadcast = self._broadcast(launch=False, list_ids=False, domain=str([('phone', '!=', False)]))
        self.assertEqual(broadcast.contact_count, 0)
        with self.assertRaises(UserError):
            broadcast.action_open_launch()

    def test_test_message(self):
        broadcast = self._broadcast(launch=False)
        wizard = self.env['om.whatsapp.broadcast.test'].with_user(self.user).create(
            {'broadcast_id': broadcast.id, 'number': '+32470777777'})
        with fake_meta() as meta:
            wizard.action_send()
            self.assertEqual(self._numbers(meta), ['32470777777'])
            with patch.object(MetaApi, 'send_message', side_effect=MetaApiError('No', 131026)), \
                    self.assertRaisesRegex(UserError, 'Meta says: No'):
                wizard.action_send()
        self.assertEqual((broadcast.state, broadcast.recipient_count), ('draft', 0))
