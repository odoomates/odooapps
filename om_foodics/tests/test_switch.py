from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DAY, FoodicsCommon, mock_foodics


@tagged('post_install', '-at_install')
class TestFoodicsSwitch(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend.write({'mode': 'switch', 'cutover_date': '2026-12-03'})
        cls.connect()

    def test_balances_entry(self):
        with mock_foodics(self.routes()):
            self.backend._fdk_import_customers()
        with self.assertRaises(UserError):
            self.backend.action_switch_balances()
        account = self.company_data['default_account_revenue'].copy({'code': '999001', 'name': 'Opening'})
        self.backend.balance_account_id = account
        self.backend.action_switch_balances()
        move = self.backend.balance_move_id
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.date, fields.Date.to_date('2026-12-03'))
        sara = self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-1')
        receivable = move.line_ids.filtered(lambda line: line.partner_id == sara)
        self.assertAlmostEqual(receivable.debit, 120.5)
        self.assertEqual(receivable.account_id, sara.property_account_receivable_id)
        self.assertAlmostEqual(move.line_ids.filtered(lambda line: line.account_id == account).credit, 120.5)
        # made again while a draft: still one entry
        self.backend.action_switch_balances()
        self.assertFalse(move.exists())
        self.assertEqual(self.env['account.move'].search_count([('ref', '=', self.backend.balance_move_id.ref)]), 1)

    def test_history_ranges(self):
        self.backend.write({'summary_from': '2026-11-29', 'full_from': DAY})
        self.backend.action_switch_history()
        jobs = self.env['om.connector.job'].search(self.backend._connector_job_domain())
        payloads = sorted((j.payload['branch'], j.payload['date'], j.payload['summary']) for j in jobs)
        br1, br2 = self.branch('br-1').id, self.branch('br-2').id
        expected = sorted([(b, d, s) for b in (br1, br2) for d, s in (
            ('2026-11-29', True), ('2026-11-30', True), (DAY, False), ('2026-12-02', False))])
        self.assertEqual(payloads, expected)

    def test_finish_and_read_only(self):
        with self.assertRaises(UserError):
            self.backend.action_switch_finish()
        self.backend.switch_stop_confirmed = True
        with mock_foodics(self.routes(orders=[])):
            self.backend.action_switch_catchup()
            jobs = self.env['om.connector.job'].search(self.backend._connector_job_domain()
                                                       + [('state', '=', 'pending')])
            self.assertTrue(jobs)
            for job in jobs:
                job.sudo()._run()
        self.backend.action_switch_finish()
        self.assertEqual(self.backend.mode, 'switched')
        self.assertTrue(self.backend.switch_report_id)
        self.assertEqual(self.backend.switch_report_id.res_model, 'res.company')
        self.assertIn(b"section,foodics_id", self.backend.switch_report_id.raw.content)
        with self.assertRaises(UserError):
            self.backend.session_mode = 'till'
        with self.assertRaises(UserError):
            self.backend.action_import_menu()
        self.assertFalse(self.backend._fdk_schedule_orders())
        self.backend.name = 'Renamed'
        self.backend.action_switch_reopen()
        self.assertEqual(self.backend.mode, 'switch')
