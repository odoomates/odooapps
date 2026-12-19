from datetime import datetime

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import QueueCommon


@tagged('post_install', '-at_install')
class TestQueue(QueueCommon):

    def test_call_next_order(self):
        """ Priority tokens first, then the high priority services, then first come first served. """
        with freeze_time('2026-03-02 09:00'):
            a1 = self.issue(self.general)
        with freeze_time('2026-03-02 09:01'):
            b1 = self.issue(self.payments)
        with freeze_time('2026-03-02 09:02'):
            a2 = self.issue(self.general)
        with freeze_time('2026-03-02 09:03'):
            a3 = self.issue(self.general, priority=True)
        with freeze_time('2026-03-02 09:10'):
            counter = self.counter_1.with_user(self.user)
            counter.call_next()
            self.assertEqual(a3.state, 'called', "The priority token comes first.")
            counter.call_next()
            self.assertEqual(a1.state, 'called', "Then the oldest token.")
            self.assertEqual(a3.state, 'done', "Call Next closes the token still at the counter.")
            self.payments.priority = '1'
            counter.call_next()
            self.assertEqual(b1.state, 'called', "A high priority service goes before an older token.")
            counter.call_next()
            self.assertEqual(a2.state, 'called')
            self.assertEqual(a2.counter_id, self.counter_1)
            self.assertEqual(a2.called_by, self.user)

    def test_counter_services(self):
        """ A counter calls its services only, and the tokens transferred to it before the others. """
        with freeze_time('2026-03-02 09:00'):
            a1 = self.issue(self.general)
            b1 = self.issue(self.payments)
            self.counter_2.call_next()
            self.assertEqual(b1.state, 'called')
            self.counter_2.call_next()
            self.assertEqual(a1.state, 'waiting', "Counter 2 does not call General.")
            self.assertFalse(self.counter_2.token_id)
            # sent to counter 2 with Payments: only counter 2 calls it now
            self.counter_1.call_next()
            self.assertEqual(a1.state, 'called')
            self.counter_1.token_action(a1.id, 'transfer', self.payments.id, self.counter_2.id)
            self.assertEqual((a1.state, a1.service_id, a1.counter_id), ('waiting', self.payments, self.counter_2))
            self.counter_1.call_next()
            self.assertEqual(a1.state, 'waiting', "Counter 1 cannot take a token sent to counter 2.")
            self.counter_2.call_next()
            self.assertEqual(a1.state, 'called')
            self.assertEqual(a1.name, 'A-001', "A transferred token keeps its number.")

    def test_daily_numbering(self):
        """ Each service starts at 1 every day; the tokens of the day before are closed. """
        with freeze_time('2026-03-02 09:00'):
            tokens = self.issue(self.general) | self.issue(self.general) | self.issue(self.payments)
            self.assertEqual(tokens.mapped('name'), ['A-001', 'A-002', 'B-001'])
            self.counter_1.call_next()
        with freeze_time('2026-03-03 08:00'):
            a1 = self.issue(self.general)
            self.assertEqual(a1.name, 'A-001')
            self.assertEqual(tokens.mapped('state'), ['cancelled', 'cancelled', 'waiting'],
                             "The General tokens of yesterday are closed, Payments starts tomorrow.")
            self.assertEqual(self.issue(self.payments).name, 'B-001')
            self.assertEqual(tokens[2].state, 'cancelled')
            self.assertEqual(self.counter_1.call_next()['token']['id'], a1.id,
                             "The counter calls the tokens of today only.")

    def test_daily_numbering_time_zone(self):
        """ The day is the day of the queue, not the UTC day. """
        self.queue.tz = 'Asia/Kolkata'
        with freeze_time('2026-03-02 17:00'):
            self.assertEqual(self.issue(self.general).name, 'A-001')
        with freeze_time('2026-03-02 19:00'):
            # 00:30 on 3 March in India
            token = self.issue(self.general)
            self.assertEqual(token.name, 'A-001')
            self.assertEqual(str(token.date), '2026-03-03')

    def test_numbering_without_reset(self):
        self.queue.reset_daily = False
        with freeze_time('2026-03-02 09:00'):
            self.issue(self.general)
        with freeze_time('2026-03-03 09:00'):
            self.assertEqual(self.issue(self.general).name, 'A-002')

    def test_state_transitions(self):
        """ The status follows the counter: no token is done before it was called. """
        token = self.issue(self.general, partner=self.partner)
        counter = self.counter_1.with_user(self.user)
        for action in ('done', 'no_show', 'start', 'recall'):
            with self.assertRaises(UserError, msg=f"{action} on a waiting token"):
                counter.token_action(token.id, action)
        self.assertEqual(token.state, 'waiting')
        with self.assertRaises(UserError):
            token.with_user(self.user).write({'state': 'done'})
        counter.call_next()
        counter.token_action(token.id, 'recall')
        self.assertEqual(token.call_count, 2)
        counter.token_action(token.id, 'start')
        self.assertEqual(token.state, 'serving')
        for action in ('no_show', 'recall', 'start'):
            with self.assertRaises(UserError, msg=f"{action} on a token being served"):
                counter.token_action(token.id, action)
        counter.token_action(token.id, 'done')
        self.assertEqual(token.state, 'done')
        for action in ('done', 'no_show', 'start', 'transfer'):
            with self.assertRaises(UserError, msg=f"{action} on a closed token"):
                counter.token_action(token.id, action)
        with self.assertRaises(UserError):
            token.action_cancel()

    def test_opening_hours(self):
        self.queue.write({'hour_from': 8, 'hour_to': 17})
        with freeze_time(datetime(2026, 3, 2, 18, 0)):
            with self.assertRaises(UserError):
                self.queue.with_user(self.user).issue_from_reception(self.general.id)
            # other modules may still issue, such as an appointment checked in late
            self.assertTrue(self.issue(self.general))
        with freeze_time(datetime(2026, 3, 2, 9, 0)):
            values = self.queue.with_user(self.user).issue_from_reception(self.general.id, phone="123")
            self.assertEqual(values['phone'], "123")
