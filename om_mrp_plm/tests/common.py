from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user


class PlmCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['om.mrp.change.approver'].search([]).active = False
        cls.engineer = new_test_user(cls.env, 'plm_engineer', 'om_mrp_plm.group_plm_user')
        cls.approver = new_test_user(cls.env, 'plm_approver', 'mrp.group_mrp_user')
        cls.worker = new_test_user(cls.env, 'plm_worker', 'mrp.group_mrp_user')
        cls.mrp_manager = new_test_user(cls.env, 'plm_mrp_manager', 'mrp.group_mrp_manager')
        cls.rule = cls.env['om.mrp.change.approver'].create({
            'name': 'Production', 'user_ids': [Command.set(cls.approver.ids)]})
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.saw, cls.bench = cls.env['mrp.workcenter'].create([{'name': 'Saw'}, {'name': 'Bench'}])
        cls.table, cls.top, cls.leg, cls.screw, cls.dust = cls.env['product.product'].create([
            {'name': name, 'is_storable': True} for name in ('Table', 'Top', 'Leg', 'Screw', 'Sawdust')])
        cls.bom = cls.make_bom(cls.table, [(cls.top, 1), (cls.leg, 4), (cls.screw, 16)])
        cls.bom.operation_ids = [
            Command.create({'name': 'Cut', 'workcenter_id': cls.saw.id, 'time_cycle_manual': 10, 'sequence': 1}),
            Command.create({'name': 'Assemble', 'workcenter_id': cls.bench.id, 'time_cycle_manual': 20, 'sequence': 2}),
        ]
        cls.bom.bom_line_ids[0].operation_id = cls.bom.operation_ids[0]
        cls.bom.byproduct_ids = [Command.create({'product_id': cls.dust.id, 'product_qty': 2, 'cost_share': 5})]

    @classmethod
    def make_bom(cls, product, components, **values):
        return cls.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id,
            'uom_id': product.uom_id.id,
            'bom_line_ids': [Command.create({'product_id': p.id, 'product_qty': qty}) for p, qty in components],
            **values,
        })

    def make_change(self, bom=None, **values):
        return self.env['om.mrp.change'].with_user(self.engineer).create({
            'name': 'Better', 'base_bom_id': (bom or self.bom).id, **values})

    def line_of(self, bom, product):
        return bom.with_context(active_test=False).bom_line_ids.filtered(lambda line: line.product_id == product)

    def set_quantity(self, change, product, quantity):
        self.line_of(change.new_bom_id, product).with_user(self.engineer).product_qty = quantity

    def approve(self, change):
        change.with_user(self.engineer).action_submit()
        change.with_user(self.approver).action_agree()
        self.assertEqual(change.state, 'approved')

    def apply(self, change):
        self.approve(change)
        change.with_user(self.engineer).action_put_in_use()
        self.assertEqual(change.state, 'done')
        return change.new_bom_id.sudo()

    def make_revision(self, bom=None, product=None, quantity=20):
        change = self.make_change(bom)
        self.set_quantity(change, product or self.screw, quantity)
        return self.apply(change)

    def make_order(self, product=None, quantity=1, confirm=False, **values):
        order = self.env['mrp.production'].create({
            'product_id': (product or self.table).id, 'product_qty': quantity, **values})
        if confirm:
            order.action_confirm()
        return order

    def rows(self, old, new):
        """ The comparison as {(item, label or kind): (old, new)} """
        sections = old._om_plm_compare(old._om_plm_snapshot(), new._om_plm_snapshot())
        return {
            (row['item'], row['label'] or row['kind']): (row['old'], row['new'])
            for section in sections for row in section['rows']
        }
