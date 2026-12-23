from odoo.fields import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCostSheetMrp(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.saw = cls.env['mrp.workcenter'].create({
            'name': 'Saw', 'costs_hour': 60, 'time_start': 10, 'time_stop': 5, 'time_efficiency': 80})
        cls.table, cls.top, cls.leg, cls.glue, cls.dust = cls.env['product.product'].create([
            {'name': name, 'is_storable': True, 'standard_price': cost}
            for name, cost in (('Table', 0), ('Top', 31), ('Leg', 7), ('Glue', 3), ('Dust', 0))])
        cls.top_bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.top.product_tmpl_id.id, 'product_qty': 2,
            'bom_line_ids': [Command.create({'product_id': cls.glue.id, 'product_qty': 5})],
            'operation_ids': [Command.create({
                'name': 'Glue', 'workcenter_id': cls.saw.id, 'time_cycle_manual': 8})]})
        cls.bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.table.product_tmpl_id.id, 'product_qty': 4, 'extra_cost': 2.5,
            'bom_line_ids': [
                Command.create({'product_id': cls.top.id, 'product_qty': 4}),
                Command.create({'product_id': cls.leg.id, 'product_qty': 1.5, 'uom_id': cls.dozen.id})],
            'operation_ids': [Command.create({
                'name': 'Cut', 'workcenter_id': cls.saw.id, 'time_cycle_manual': 12})],
            'byproduct_ids': [Command.create({'product_id': cls.dust.id, 'product_qty': 1, 'cost_share': 10})]})
        cls.sheet = cls.env['om.cost.sheet'].create({
            'title': 'Tables', 'product_id': cls.table.id, 'quantity': 4,
            'line_ids': [Command.create({'name': 'Drawing', 'cost_type': 'other', 'basis': 'job', 'cost_unit': 100})]})

    def test_load_bom(self):
        sheet = self.sheet
        sheet.action_load_bom()
        self.assertEqual(sheet.bom_id, self.bom)
        expected = self.table._compute_bom_price(self.bom)
        self.assertAlmostEqual((sheet.amount_cost - 100) / 4, expected, places=2)
        sheet.action_load_bom()
        self.assertAlmostEqual((sheet.amount_cost - 100) / 4, expected, places=2)
        # five tables take two cycles of four, one setup
        sheet.quantity = 5
        cut = sheet.line_ids.filtered(lambda line: line.name == 'Cut')
        self.assertAlmostEqual(cut.total_quantity, 0.5)
        sheet.product_uom_id = self.dozen
        sheet.quantity = 1
        sheet.action_load_bom()
        self.assertAlmostEqual(sheet.line_ids.filtered(lambda line: line.product_id == self.leg).total_quantity, 4.5)
        cut = sheet.line_ids.filtered(lambda line: line.name == 'Cut')
        self.assertAlmostEqual(cut.total_quantity, 0.75)

    def test_detail(self):
        sheet = self.sheet
        sheet.bom_detail = True
        sheet.action_load_bom()
        self.assertNotIn(self.top, sheet.line_ids.product_id)
        self.assertAlmostEqual(
            sheet.line_ids.filtered(lambda line: line.product_id == self.glue).total_quantity, 10)
        # four tops are made two by two: two cycles of 10 minutes at 80%
        glue = sheet.line_ids.filtered(lambda line: line.name == 'Glue' and line.workcenter_id)
        self.assertAlmostEqual(glue._quantity_at(4) * 60, 20)

    def test_create_bom(self):
        sheet = self.sheet
        self.bom.byproduct_ids.unlink()
        sheet.action_load_bom()
        sheet.line_ids.filtered(lambda line: line.product_id == self.leg).wastage = 10
        bom = self.env['mrp.bom'].browse(sheet.action_create_bom()['res_id'])
        self.assertAlmostEqual(self.table._compute_bom_price(bom), sheet.amount_direct / 4, places=2)
        self.assertEqual(len(bom.operation_ids), 1)
