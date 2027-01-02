from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestMaintenanceStock(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context={**cls.env.context, 'tracking_disable': True})
        cls.stock = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        cls.filter = cls.env['product.product'].create({'name': 'Filter', 'is_storable': True, 'standard_price': 12})
        cls.belt = cls.env['product.product'].create({
            'name': 'Belt', 'is_storable': True, 'tracking': 'lot', 'standard_price': 5})
        cls.motor = cls.env['product.product'].create({
            'name': 'Motor', 'is_storable': True, 'tracking': 'serial', 'standard_price': 100})
        cls.lots = cls.env['stock.lot'].create([
            {'name': name, 'product_id': product.id}
            for name, product in (('L1', cls.belt), ('L2', cls.belt), ('S1', cls.motor), ('S2', cls.motor))])
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(cls.filter, cls.stock, 10)
        for lot, quantity in zip(cls.lots, (3, 5, 1, 1), strict=True):
            Quant._update_available_quantity(lot.product_id, cls.stock, quantity, lot_id=lot)
        cls.equipment = cls.env['maintenance.equipment'].create({'name': 'Pump'})
        cls.request = cls.env['maintenance.request'].create({
            'name': 'Service', 'equipment_id': cls.equipment.id,
            'part_ids': [Command.create({'product_id': cls.filter.id, 'quantity': 4})]})
        cls.part = cls.request.part_ids

    def _available(self, product, lot=None):
        return self.env['stock.quant']._get_available_quantity(product, self.stock, lot_id=lot)

    def test_plan_parts_copied(self):
        plan = self.env['om.maintenance.plan'].create({
            'name': 'Filters', 'equipment_id': self.equipment.id, 'lead_days': 0,
            'part_ids': [Command.create({'product_id': self.filter.id, 'quantity': 2}),
                         Command.create({'name': 'Rag'})]})
        request = plan.line_ids._create_due_requests()
        self.assertEqual(request.part_ids.mapped('name'), ['Filter', 'Rag'])
        self.assertEqual(request.part_ids[0].uom_id, self.filter.uom_id)
        self.assertEqual(request.parts_location_id, self.stock)
        self.assertEqual(request.part_ids.mapped('status'), ['available', False])
        request.action_fill_planned_parts()
        request.state = 'done'
        self.assertEqual(request.part_ids[0].consumed_qty, 2)

    def test_reserve_consume_release(self):
        self.request.action_reserve_parts()
        self.assertEqual((self.part.status, self.part.reserved_qty), ('reserved', 4))
        self.assertEqual(self._available(self.filter), 6)
        self.part.use_qty = 1
        self.request.action_consume_parts()
        self.assertEqual((self.part.consumed_qty, self.part.reserved_qty, self.part.use_qty), (1, 3, 0))
        self.assertEqual(self.filter.qty_available, 9)
        self.assertEqual(self.part.move_ids.filtered(lambda m: m.state == 'done').location_dest_id,
                         self.env.company.maintenance_location_id)
        with self.assertRaises(UserError):
            self.request.action_consume_parts()
        self.request.state = 'done'
        self.assertEqual(self.filter.qty_available, 9, "only what was entered as used leaves the stock")
        self.assertEqual(self._available(self.filter), 9, "the rest is free again")
        self.assertAlmostEqual(self.request.parts_cost, 12)

    def test_use_more_than_planned(self):
        self.request.action_reserve_parts()
        self.part.use_qty = 6
        self.request.action_consume_parts()
        self.assertEqual((self.part.consumed_qty, self.part.status), (6, 'used'))
        self.assertEqual(self.filter.qty_available, 4)

    def test_cancel_releases(self):
        self.request.action_reserve_parts()
        self.request.cancel_equipment_request()
        self.assertEqual(self._available(self.filter), 10)
        self.request.unlink()

    def test_used_parts_are_kept(self):
        self.part.use_qty = 1
        self.request.action_consume_parts()
        for record in (self.part, self.request):
            with self.assertRaises(UserError):
                record.unlink()
        with self.assertRaises(UserError):
            self.part.product_id = self.belt

    def test_lots(self):
        l1, l2, s1, s2 = self.lots
        self.request.part_ids = [
            Command.create({'product_id': self.belt.id, 'quantity': 4, 'use_qty': 4,
                            'lot_ids': [Command.set((l2 | l1).ids)]}),
            Command.create({'product_id': self.motor.id, 'quantity': 1, 'use_qty': 1,
                            'lot_ids': [Command.set(s2.ids)]}),
        ]
        belt, motor = self.request.part_ids[1:]
        self.request.action_consume_parts()
        self.assertEqual(motor.move_ids.lot_ids, s2)
        self.assertEqual((self._available(self.motor, s1), self._available(self.motor, s2)), (1, 0))
        self.assertEqual(sum(belt.move_ids.move_line_ids.mapped('quantity')), 4)
        self.assertEqual(self._available(self.belt), 4)
        motor.write({'use_qty': 2, 'lot_ids': [Command.set(s1.ids)]})
        with self.assertRaisesRegex(UserError, "serial numbers"):
            self.request.action_consume_parts()
        motor.lot_ids = False
        with self.assertRaisesRegex(UserError, "Choose the lots"):
            self.request.action_consume_parts()

    def _return(self, quantity, index=0):
        wizard = self.env['om.maintenance.part.return'].browse(self.request.action_return_parts()['res_id'])
        wizard.line_ids[index].quantity = quantity
        return wizard

    def test_return(self):
        s1 = self.lots[2]
        self.part.use_qty = 4
        self.request.part_ids = [Command.create({
            'product_id': self.motor.id, 'quantity': 1, 'use_qty': 1, 'lot_ids': [Command.set(s1.ids)]})]
        self.request.action_consume_parts()
        self.request.state = 'done'
        self.assertAlmostEqual(self.equipment.parts_cost, 148)
        self._return(3).action_return()
        self.assertEqual((self.part.consumed_qty, self.filter.qty_available), (1, 9))
        with self.assertRaisesRegex(UserError, "more than"):
            self._return(2).action_return()
        self._return(1, index=1).action_return()
        self.assertEqual(self._available(self.motor, s1), 1)
        self.request.invalidate_recordset()
        self.equipment.invalidate_recordset()
        self.assertAlmostEqual(self.request.parts_cost, 12)
        self.assertAlmostEqual(self.equipment.parts_cost, 12)
        stale = self._return(1)
        self._return(1).action_return()
        with self.assertRaisesRegex(UserError, "more than"):
            stale.action_return()

    def test_rights(self):
        user = new_test_user(self.env, 'parts_user', groups='base.group_user')
        self.request.user_ids = user
        self.part.with_user(user).use_qty = 1
        with self.assertRaises(AccessError):
            self.request.with_user(user).action_consume_parts()
        with self.assertRaises(AccessError):
            self.request.with_user(user).state = 'done'
        self.assertEqual(self.filter.qty_available, 10)
        user.group_ids += self.env.ref('stock.group_stock_user')
        self.request.with_user(user).state = 'done'
        self.assertEqual(self.part.consumed_qty, 1)
        self.assertEqual(self.request.close_date, fields.Date.today())

    def test_scrap_location_unchanged(self):
        scrap = self.env.company.scrap_location_id
        self.part.use_qty = 1
        self.request.action_consume_parts()
        self.env.company.invalidate_recordset()
        self.assertEqual(self.env.company.scrap_location_id, scrap)
        self.assertNotEqual(self.env.company.maintenance_location_id, scrap)
