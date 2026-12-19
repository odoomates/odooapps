from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMaintenancePlan(TransactionCase):

    def test_maintenance_status(self):
        equipment = self.env['maintenance.equipment'].create({'name': 'Plan Press'})
        self.assertEqual(equipment.om_plan_status, 'ok')
        Request = self.env['maintenance.request']
        done = Request.create({'name': 'Oil change', 'equipment_id': equipment.id, 'state': 'done',
                               'close_date': '2026-01-10'})
        open_request = Request.create({'name': 'Noise', 'equipment_id': equipment.id,
                                       'schedule_date': '2026-03-01 08:00:00'})
        equipment.invalidate_recordset()
        self.assertEqual(equipment.om_plan_status, 'open')
        self.assertEqual(str(equipment.om_plan_last_maintenance), str(done.close_date))
        self.assertEqual(str(equipment.om_plan_next_maintenance), '2026-03-01 08:00:00')
        open_request.state = 'changes_requested'
        equipment.invalidate_recordset()
        self.assertEqual(equipment.om_plan_status, 'blocked')
        open_request.state = 'cancelled'
        equipment.invalidate_recordset()
        self.assertEqual(equipment.om_plan_status, 'ok')
        self.assertFalse(equipment.om_plan_next_maintenance)
