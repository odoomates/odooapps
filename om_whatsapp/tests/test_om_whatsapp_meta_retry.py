import json
from datetime import timedelta
from unittest.mock import patch

import requests

from odoo import fields
from odoo.tests import tagged

from odoo.addons.om_whatsapp.tools import MetaApi, MetaApiError

from .fake_meta import TOKEN, fake_meta
from .test_om_whatsapp_meta import MetaCase

REQUEST = 'odoo.addons.om_whatsapp.tools.meta_api.requests.request'


def answer(status, code=None, message='Refused', body=None):
    """ An answer of Meta: its error as JSON, or ``body`` as it is. """
    response = requests.Response()
    response.status_code = status
    response._content = body if body is not None else json.dumps({'error': {'message': message, 'code': code}}).encode()
    return response


@tagged('post_install', '-at_install')
class TestOmWhatsappMetaRetry(MetaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bob = cls.env['res.partner'].create({'name': 'Bob', 'phone': '+32470654321'})

    def _queue(self, partner=None, **values):
        partner = partner or self.alice
        self.account._om_whatsapp_receive(partner.phone, 'Hello', f'wamid.in-{partner.id}')
        message = partner._message_om_whatsapp(self.account, 'Your order is ready', partner.phone, partner=partner,
                                                  **values)
        return message._om_social_notifications()

    def _time_passes(self, notification):
        notification.om_social_retry_date = fields.Datetime.now() - timedelta(seconds=1)

    def test_what_is_temporary(self):
        """ Only an answer of Meta saying so; never the lack of one. """
        api = MetaApi(self.env, access_token=TOKEN)

        def temporary(**options):
            with patch(REQUEST, **options), self.assertRaises(MetaApiError) as caught:
                api.send_message('1', {})
            return caught.exception.temporary

        for status, code in ((400, 130429), (400, 80007), (400, 131056), (403, 4), (429, 1), (500, 131000),
                             (503, 131016), (503, 2), (500, 1)):
            self.assertTrue(temporary(return_value=answer(status, code)), (status, code))
        for status, code in ((400, 131047), (400, 131026), (401, 190), (400, 131048), (400, 131049), (403, 368),
                             (400, 100), (500, 131049), (504, 2), (400, 1)):
            self.assertFalse(temporary(return_value=answer(status, code)), (status, code))
        # a page of a proxy on the way says nothing of the message
        self.assertFalse(temporary(return_value=answer(502, body=b'<html>Bad Gateway</html>')))
        self.assertFalse(temporary(return_value=answer(500, body=b'{}')))
        for error in (requests.ReadTimeout(), requests.ConnectTimeout(), requests.ConnectionError()):
            self.assertFalse(temporary(side_effect=error), error)

    def test_retry_until_it_goes(self):
        with fake_meta() as meta:
            self._connect()
            notification = self._queue()
            meta.sent.clear()
            meta.fail_send = ('(#131056) Pair rate limit hit', 131056)
            self.env['om.social.account']._cron_meta_send_queue()
            message = notification.mail_message_id
            self.assertEqual((notification.notification_status, notification.om_social_retry_count), ('ready', 1))
            self.assertIn('Pair rate limit', message.om_social_retry_reason)
            self.assertTrue(message.om_social_retry_date)
            self.assertFalse(message.om_social_has_error)
            # not before its time
            meta.fail_send = None
            self.env['om.social.account']._cron_meta_send_queue()
            self.assertFalse(meta.sent)
            self._time_passes(notification)
            self.env['om.social.account']._cron_meta_send_queue()
            self.env['om.social.account']._cron_meta_send_queue()
        self.assertEqual(len(meta.sent), 1)
        self.assertEqual((notification.notification_status, notification.om_social_retry_date,
                          notification.failure_reason),
                         ('pending', False, False))

    def test_three_tries_with_a_growing_delay_then_failed(self):
        delays = []
        with fake_meta() as meta:
            self._connect()
            notification = self._queue()
            meta.fail_send = ('(#131056) Pair rate limit hit', 131056)
            with patch.object(type(self.env['ir.cron']), '_trigger', autospec=True) as trigger:
                for _try in range(4):
                    before = len([call for call in meta.calls if call[1].endswith('/messages')])
                    self.env['om.social.account']._cron_meta_send_queue()
                    self.assertEqual(len([call for call in meta.calls if call[1].endswith('/messages')]), before + 1)
                    if notification.om_social_retry_date:
                        self.assertEqual(trigger.call_args.kwargs['at'], [notification.om_social_retry_date])
                        wait = notification.om_social_retry_date - fields.Datetime.now()
                        delays.append(round(wait.total_seconds() / 60))
                        self._time_passes(notification)
            self.assertEqual(delays, [2, 15, 60])
            self.assertEqual(notification.notification_status, 'exception')
            self.assertIn('Tried 4 times', notification.failure_reason)
            # the user sends it again, with new tries
            meta.fail_send = None
            notification.mail_message_id.action_om_social_retry()
        self.assertEqual((notification.notification_status, notification.om_social_retry_count), ('pending', 0))

    def test_no_answer_is_never_sent_again(self):
        with fake_meta():
            self._connect()
            notification = self._queue()
        with patch(REQUEST, side_effect=requests.ReadTimeout()) as request:
            for _run in range(3):
                self.env['om.social.account']._cron_meta_send_queue()
        self.assertEqual(request.call_count, 1)
        self.assertEqual((notification.notification_status, notification.om_social_retry_date), ('exception', False))
        self.assertIn('ReadTimeout', notification.failure_reason)

    def test_a_part_sent_is_never_sent_again(self):
        """ Two files are two messages: the first went out, the second was
        refused for a moment. """
        with fake_meta() as meta:
            self._connect()
            notification = self._queue(attachments=[('a.pdf', b'%PDF-1.4 a'), ('b.pdf', b'%PDF-1.4 b')])
            ids = iter(['wamid.1'])

            def send(api, phone_number_id, payload):
                if sent := next(ids, None):
                    return sent
                raise MetaApiError('(#130429) Rate limit hit', 130429, status=400)

            with patch.object(MetaApi, 'send_message', autospec=True, side_effect=send):
                self.env['om.social.account']._cron_meta_send_queue()
        self.assertEqual(len(meta.uploads), 2)
        self.assertEqual((notification.notification_status, notification.om_social_retry_date), ('exception', False))

    def test_a_limit_of_the_account_holds_the_queue(self):
        """ The limit of the number: Meta is not asked for the next message. """
        with fake_meta() as meta:
            self._connect()
            notifications = self._queue() | self._queue(self.bob)
            meta.fail_send = ('(#130429) Rate limit hit', 130429)
            meta.calls.clear()
            self.env['om.social.account']._cron_meta_send_queue()
        self.assertEqual(len([call for call in meta.calls if call[1].endswith('/messages')]), 1)
        self.assertEqual(notifications.mapped('om_social_retry_count'), [1, 1])
        self.assertEqual(notifications.mapped('notification_status'), ['ready', 'ready'])

    def test_waiting_sent_now_or_cancelled(self):
        with fake_meta() as meta:
            self._connect()
            first, second = self._queue(), self._queue(self.bob)
            meta.fail_send = ('(#131056) Pair rate limit hit', 131056)
            self.env['om.social.account']._cron_meta_send_queue()
            meta.fail_send = None
            meta.sent.clear()
            first.mail_message_id.action_om_social_retry()
            second.mail_message_id.action_om_social_cancel()
            self._time_passes(first | second)
            self.env['om.social.account']._cron_meta_send_queue()
        self.assertEqual([payload['to'] for payload in meta.sent], ['32470123456'])
        self.assertEqual((first.notification_status, second.notification_status), ('pending', 'canceled'))
