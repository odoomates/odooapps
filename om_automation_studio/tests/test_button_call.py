# The approval of a button is asked however a client calls its method.
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, JsonRpcException, tagged
from odoo.tools import mute_logger

from .common import WorkflowCase, chain, node


@tagged('post_install', '-at_install')
class TestButtonCall(WorkflowCase, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.caller = cls.other_user
        cls.caller.write({'password': 'om-wd-caller-pw', 'group_ids': [(4, cls.env.ref('base.group_partner_manager').id)]})
        cls.partner = cls.env['res.partner'].create({'name': 'Deal', 'ref': 'big'})

    def button_workflow(self, approval=True):
        steps = [node('s', 'start', trigger='button', method='action_archive', domain="[('ref', '=', 'big')]")]
        if approval:
            steps.append(node('a', 'approval', assign='user', user_id=self.approver.id, title='Archive'))
        return self.make_workflow(chain(*steps, node('end', 'end')))

    def dataset(self, route, ids):
        self.authenticate(self.caller.login, 'om-wd-caller-pw')
        return self.make_jsonrpc_request(f'/web/dataset/{route}/res.partner/action_archive', {
            'model': 'res.partner', 'method': 'action_archive', 'args': [ids], 'kwargs': {}})

    def call_kw(self, ids):
        return self.dataset('call_kw', ids)

    def call_button(self, ids):
        return self.dataset('call_button', ids)

    def external_rpc(self, ids):
        # XML-RPC cannot answer None, what action_archive returns
        return self.make_jsonrpc_request('/jsonrpc', {'service': 'object', 'method': 'execute_kw', 'args': [
            self.env.cr.dbname, self.caller.id, 'om-wd-caller-pw', 'res.partner', 'action_archive', [ids]]})

    def json2(self, ids):
        key = self.env['res.users.apikeys'].with_user(self.caller).sudo()._generate(
            'rpc', 'test', fields.Datetime.now() + timedelta(days=1))
        return self.url_open('/json/2/res.partner/action_archive', json={'ids': ids}, headers={
            'Authorization': f'Bearer {key}', 'X-Odoo-Database': self.env.cr.dbname}).json()

    def check_waits(self, call):
        workflow = self.button_workflow()
        small = self.env['res.partner'].create({'name': 'Small'})
        result = call([self.partner.id, small.id])
        self.assertEqual(result['tag'], 'display_notification')
        self.assertTrue(self.partner.active)
        self.assertFalse(small.active, "the others go on")
        approval = self.runs_of(workflow, self.partner).approval_ids
        self.assertEqual(approval.state, 'pending')
        call([self.partner.id])
        self.assertEqual(len(self.runs_of(workflow, self.partner)), 1, "asked once")
        approval.with_user(self.approver).action_approve()
        call([self.partner.id])
        self.assertFalse(self.partner.active)

    def test_click(self):
        self.check_waits(self.call_button)

    def test_call_kw(self):
        self.check_waits(self.call_kw)

    def test_external_rpc(self):
        self.check_waits(self.external_rpc)

    def test_json2(self):
        self.check_waits(self.json2)

    def test_odoo_code_is_not_stopped(self):
        self.button_workflow()
        self.partner.with_user(self.caller).action_archive()
        self.assertFalse(self.partner.active)

    def test_without_approval_only_a_click_starts(self):
        workflow = self.button_workflow(approval=False)
        self.call_kw([self.partner.id])
        self.assertFalse(self.partner.active)
        self.assertFalse(self.runs_of(workflow))
        self.partner.active = True
        self.call_button([self.partner.id])
        self.assertTrue(self.runs_of(workflow, self.partner))

    def test_ids_of_another_type_are_refused(self):
        self.button_workflow()
        for ids in ([str(self.partner.id)], [float(self.partner.id)], str(self.partner.id)):
            with mute_logger('odoo.http'), self.assertRaises(JsonRpcException):
                self.call_kw(ids)
        self.assertTrue(self.partner.active)
