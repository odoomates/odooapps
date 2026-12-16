from datetime import date

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import PlmCommon


@tagged('post_install', '-at_install')
class TestEffectiveDate(PlmCommon):

    def setUp(self):
        super().setUp()
        self.patch(self.env.registry['ir.cron'], '_commit_progress', lambda *args, **kwargs: 1.0)
        self.Change = self.env['om.mrp.change']

    def planned(self, day, product, quantity, bom=None):
        change = self.make_change(bom, effective_date=day)
        self.set_quantity(change, product, quantity)
        self.approve(change)
        return change

    def test_timezone_of_the_company(self):
        self.env.company.tz = 'Pacific/Auckland'
        with freeze_time('2026-03-01 10:00:00'):  # 23:00 on March 1 in Auckland
            change = self.planned('2026-03-02', self.screw, 20)
            with self.assertRaises(UserError):
                change.action_put_in_use()
            self.Change._cron_put_in_use()
            self.assertEqual(change.state, 'approved')
        with freeze_time('2026-03-01 11:30:00'):  # already March 2 there
            self.Change._cron_put_in_use()
            self.assertEqual(change.state, 'done')

    def test_west(self):
        self.env.company.tz = 'America/Los_Angeles'
        with freeze_time('2026-03-02 05:00:00'):  # still March 1 there
            change = self.planned('2026-03-02', self.screw, 20)
            self.Change._cron_put_in_use()
            self.assertEqual(change.state, 'approved')
        with freeze_time('2026-03-02 09:00:00'):
            self.Change._cron_put_in_use()
            self.assertEqual(change.state, 'done')

    def test_twice(self):
        with freeze_time('2026-03-02 12:00:00'):
            change = self.planned(date(2026, 3, 2), self.screw, 20)
            self.Change._cron_put_in_use()
            family = self.bom._om_plm_family()
            self.Change._cron_put_in_use()
            self.assertEqual(self.bom._om_plm_family(), family)
            self.assertEqual(change.new_bom_id.om_revision, 2)

    def test_conflict_said_once(self):
        """ The second change of the day does not replace the first one, and the others go on. """
        other_bom = self.make_bom(self.top, [(self.screw, 1)])
        with freeze_time('2026-03-02 12:00:00'):
            first = self.planned('2026-03-02', self.screw, 20)
            second = self.planned('2026-03-02', self.leg, 3)
            third = self.planned('2026-03-02', self.screw, 2, other_bom)
            self.Change._cron_put_in_use()
            self.assertEqual((first + second + third).mapped('state'), ['done', 'approved', 'done'])
            self.assertTrue(second.problem)
            self.assertEqual(self.line_of(first.new_bom_id, self.leg).product_qty, 4)
            messages = len(second.message_ids)
            self.assertEqual(second.activity_ids.user_id, self.engineer)
            self.Change._cron_put_in_use()
            self.assertEqual(len(second.message_ids), messages)
            self.assertEqual(len(second.activity_ids), 1)

    def test_past(self):
        with freeze_time('2026-03-02 12:00:00'):
            change = self.make_change(effective_date='2026-03-01')
            self.set_quantity(change, self.screw, 20)
            with self.assertRaisesRegex(UserError, "in the past"):
                change.action_submit()

    def test_no_date_waits(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        self.approve(change)
        self.Change._cron_put_in_use()
        self.assertEqual(change.state, 'approved')
