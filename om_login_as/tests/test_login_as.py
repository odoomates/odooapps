# Login as a user: a Settings user works as another user in their own
# session, within limits, and comes back.
import json
import time
from unittest.mock import patch

from odoo import http
from odoo.http import root
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestLoginAs(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.password = 'om-login-as-test-pw'
        cls.admin = new_test_user(cls.env, 'om_login_as_admin', password=cls.password,
                                  groups='base.group_user,base.group_system,base.group_partner_manager,'
                                         'om_login_as.group_login_as')
        cls.user = new_test_user(cls.env, 'om_login_as_user', password=cls.password,
                                 groups='base.group_user,base.group_partner_manager')
        cls.partner = cls.env['res.partner'].create({'name': 'Login as Partner'})
        # rights the admin does not have, whatever the other modules give every user
        cls.extra_rights = cls.env['res.groups'].create({'name': 'Login as Extra Rights'})

    def setUp(self):
        super().setUp()
        self.authenticate(self.admin.login, self.password)
        self.logged = []
        # what the start and the end write, the chatter or the audit log
        self.startPatcher(patch.object(
            type(self.env['res.users']), '_om_login_as_log', autospec=True,
            side_effect=lambda user, viewer, detail: self.logged.append((user.id, viewer.id, detail))))

    def make_jsonrpc_request(self, route, params=None):
        # Odoo 16's HttpCase has no make_jsonrpc_request
        response = self.url_open(route, data=json.dumps({
            'jsonrpc': '2.0', 'method': 'call', 'id': 0, 'params': params or {},
        }), headers={'Content-Type': 'application/json'})
        response.raise_for_status()
        return response.json()['result']

    def _url(self, model, method, route):
        # call_button has no model/method in its URL on Odoo 16
        return '/web/dataset/call_button' if route == 'call_button' else f'/web/dataset/{route}/{model}/{method}'

    def _call(self, model, method, args, kwargs=None, route='call_kw'):
        return self.make_jsonrpc_request(self._url(model, method, route), {
            'model': model, 'method': method, 'args': args, 'kwargs': kwargs or {},
        })

    def _error(self, model, method, args, route='call_button'):
        response = self.url_open(self._url(model, method, route), data=json.dumps({
            'jsonrpc': '2.0', 'method': 'call', 'id': 1,
            'params': {'model': model, 'method': method, 'args': args, 'kwargs': {}},
        }), headers={'Content-Type': 'application/json'})
        return response.json()['error']['data']['message']

    def _start(self, user=None):
        return self._call('res.users', 'action_om_login_as', [(user or self.user).ids], route='call_button')

    def _uid(self):
        return self.make_jsonrpc_request('/web/session/get_session_info', {})['uid']

    def test_who_may_log_in_as_whom(self):
        self.assertFalse(self.user._om_login_as_refusal(self.admin))
        self.assertIn('Only Settings users', self.user._om_login_as_refusal(self.user))
        settings_only = new_test_user(self.env, 'om_login_as_settings', groups='base.group_user,base.group_system')
        self.assertIn('right to log in as', self.user._om_login_as_refusal(settings_only))
        self.assertIn('yourself', self.admin._om_login_as_refusal(self.admin))
        self.assertIn('administrator', self.env.ref('base.user_admin')._om_login_as_refusal(self.admin))
        other_admin = new_test_user(self.env, 'om_login_as_admin2', groups='base.group_user,base.group_system')
        self.assertIn('administrator', other_admin._om_login_as_refusal(self.admin))
        portal = new_test_user(self.env, 'om_login_as_portal', groups='base.group_portal')
        self.assertIn('internal', portal._om_login_as_refusal(self.admin))
        archived = new_test_user(self.env, 'om_login_as_archived', groups='base.group_user')
        archived.active = False
        self.assertIn('internal', archived._om_login_as_refusal(self.admin))
        # nobody gets more rights than they have
        richer = new_test_user(self.env, 'om_login_as_richer', groups='base.group_user')
        richer.groups_id |= self.extra_rights
        self.assertIn('rights you do not have', richer._om_login_as_refusal(self.admin))

    @mute_logger('odoo.http')
    def test_work_as_the_user_and_come_back(self):
        result = self._start()
        self.assertEqual(result['type'], 'ir.actions.act_url')
        info = self.make_jsonrpc_request('/web/session/get_session_info', {})
        self.assertEqual(info['uid'], self.user.id)
        self.assertEqual(info['om_login_as']['name'], self.user.name)
        self.assertEqual(info['om_login_as']['by'], self.admin.name)
        # the page of the web client too, although /web is served without a user
        self.assertIn('"om_login_as"', self.url_open('/web').text)
        # writes are allowed, made as the user
        self._call('res.partner', 'write', [self.partner.ids, {'comment': 'As the user'}])
        self.assertEqual(str(self.partner.comment), '<p>As the user</p>')
        self.assertEqual(self.partner.write_uid, self.user)
        # not twice, and no preview of oneself in between
        self.assertIn('come back to yourself first', self._error('res.users', 'action_om_login_as', self.user.ids))
        result = self.make_jsonrpc_request('/om_login_as/stop', {})
        self.assertIn(f'id={self.user.id}&', result['url'])
        self.assertEqual(self._uid(), self.admin.id)
        self.assertEqual([entry[:2] for entry in self.logged], [(self.user.id, self.admin.id)] * 2)
        self.assertIn('logged in as', self.logged[0][2])
        self.assertIn('came back', self.logged[1][2])

    @mute_logger('odoo.http')
    def test_refused_starts(self):
        admin = self.env.ref('base.user_admin')
        self.assertIn('administrator', self._error('res.users', 'action_om_login_as', admin.ids))
        self.authenticate(self.user.login, self.password)
        colleague = new_test_user(self.env, 'om_login_as_colleague', groups='base.group_user')
        self.assertIn('Only Settings users', self._error('res.users', 'action_om_login_as', colleague.ids))
        self.assertFalse(self.logged)

    def test_the_time_limit_ends_it(self):
        self.env['ir.config_parameter'].set_param('om_login_as.minutes', '5')
        self._start()
        session = self.session.sid
        store = root.session_store
        stored = store.get(session)
        self.assertAlmostEqual(stored['om_login_as']['until'], time.time() + 300, delta=30)
        self.assertEqual(self._uid(), self.user.id)
        stored['om_login_as'] = dict(stored['om_login_as'], until=time.time() - 1)
        store.save(stored)
        self.assertEqual(self._uid(), self.admin.id)
        self.assertIn('time limit', self.logged[-1][2])

    def test_losing_the_right_ends_it(self):
        self._start()
        self.assertEqual(self._uid(), self.user.id)
        self.user.groups_id |= self.extra_rights
        self.assertEqual(self._uid(), self.admin.id)
        self.assertIn('no longer allowed', self.logged[-1][2])

    def test_signing_out_ends_it(self):
        self._start()
        self.url_open('/web/session/logout', data={'csrf_token': http.Request.csrf_token(self)}, allow_redirects=False)
        self.assertIn('signed out', self.logged[-1][2])


@tagged('post_install', '-at_install')
class TestLoginAsLog(TransactionCase):

    def test_start_and_end_are_logged(self):
        admin = new_test_user(self.env, 'om_login_as_log_admin',
                              groups='base.group_user,base.group_system,om_login_as.group_login_as')
        user = new_test_user(self.env, 'om_login_as_log_user', groups='base.group_user')
        if 'om.user.audit.log' in self.env:
            # with User Audit & Sessions, the line goes to the audit log, under the administrator
            Log = type(self.env['om.user.audit.log'])
            with patch.object(Log, '_om_log', autospec=True) as log:
                user._om_login_as_log(admin, 'Admin logged in as User')
            self.assertEqual(log.call_args.kwargs['user_id'], admin.id)
            self.assertEqual(log.call_args.kwargs['detail'], 'Admin logged in as User')
        else:
            user._om_login_as_log(admin, 'Admin logged in as User')
            note = user.partner_id.message_ids.filtered(lambda message: 'Admin logged in as User' in str(message.body))
            self.assertEqual(note.author_id, admin.partner_id)
            self.assertEqual(note.subtype_id, self.env.ref('mail.mt_note'))
