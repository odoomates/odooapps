from odoo.fields import Command
from odoo.tests import tagged

from .common import PlmCommon


@tagged('post_install', '-at_install')
class TestComparison(PlmCommon):

    def test_everything_compared(self):
        self.bom.allow_operation_dependencies = True
        attribute = self.env['product.attribute'].create({
            'name': 'Color', 'value_ids': [Command.create({'name': name}) for name in ('Red', 'Blue')]})
        template = self.table.product_tmpl_id
        template.attribute_line_ids = [Command.create({
            'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})]
        red = template.attribute_line_ids.product_template_value_ids[0]
        new = self.make_change().new_bom_id.sudo()
        self.assertFalse(self.rows(self.bom, new))

        new.write({'product_qty': 2, 'type': 'phantom', 'code': 'T2'})
        self.line_of(new, self.screw).write({'product_qty': 1.5, 'uom_id': self.dozen.id})
        self.line_of(new, self.leg).bom_product_template_attribute_value_ids = red
        self.line_of(new, self.top).operation_id = new.operation_ids[1]
        new.operation_ids[0].write({'time_cycle_manual': 12.5, 'workcenter_id': self.bench.id})
        new.operation_ids[1].blocked_by_operation_ids = new.operation_ids[0]
        new.byproduct_ids.write({'product_qty': 3, 'cost_share': 7})
        rows = self.rows(self.bom, new)
        for key, values in {
            ('', 'Quantity'): ('1', '2'),
            ('', 'BoM Type'): ('Manufacture this product', 'Kit'),
            ('', 'Reference'): ('', 'T2'),
            ('Screw', 'Quantity'): ('16', '1.5'),
            ('Screw', 'Unit'): (self.unit.name, self.dozen.name),
            ('Leg', 'Apply on Variants'): ('', red.display_name),
            ('Top', 'Consumed in Operation'): ('Cut', 'Assemble'),
            ('Cut', 'Duration (minutes)'): ('10', '12.5'),
            ('Cut', 'Work Center'): ('Saw', 'Bench'),
            ('Assemble', 'Blocked By'): ('', 'Cut'),
            ('Sawdust', 'Quantity'): ('2', '3'),
            ('Sawdust', 'Cost Share (%)'): ('5', '7'),
        }.items():
            self.assertEqual(rows.pop(key, None), values, key)
        self.assertFalse(rows)

    def test_added_removed_replaced(self):
        new = self.make_change().new_bom_id.sudo()
        self.line_of(new, self.leg).unlink()
        self.line_of(new, self.screw).product_id = self.dust
        new.bom_line_ids = [Command.create({'product_id': self.env['product.product'].create({'name': 'Glue'}).id})]
        new.operation_ids[0].sequence = 9
        new.operation_ids = [Command.create({'name': 'Paint', 'workcenter_id': self.bench.id, 'sequence': 10})]
        rows = self.rows(self.bom, new)
        self.assertIn('Quantity: 4', rows['Leg', 'removed'][0])
        self.assertEqual(rows['Screw', 'Component'], ('Screw', 'Sawdust'))
        self.assertIn('Quantity: 1', rows['Glue', 'added'][1])
        self.assertIn('Paint', [item for item, kind in rows if kind == 'added'])
        self.assertEqual(rows['', 'Order of the operations'], ('Cut, Assemble', 'Assemble, Cut, Paint'))

    def test_typed_again(self):
        """ Removing a line and typing it again is no change. """
        new = self.make_change().new_bom_id.sudo()
        self.line_of(new, self.screw).unlink()
        new.bom_line_ids = [Command.create({'product_id': self.screw.id, 'product_qty': 16})]
        operation = new.operation_ids[0]
        operation.unlink()
        again = self.env['mrp.routing.workcenter'].create({
            'bom_id': new.id, 'name': 'Cut', 'workcenter_id': self.saw.id, 'time_cycle_manual': 10, 'sequence': 1})
        self.line_of(new, self.top).operation_id = again
        self.assertFalse(self.rows(self.bom, new))

    def test_kept_after(self):
        """ The comparison of a change in use says what it changed, whatever happens later to the BoM. """
        new = self.make_revision()
        change = new.om_change_id
        self.line_of(new, self.screw).product_qty = 50
        change.invalidate_recordset()
        self.assertIn('20', change.comparison)
        self.assertNotIn('50', change.comparison)

    def test_compare_wizard(self):
        second = self.make_revision()
        third = self.make_revision(second, self.leg, 3)
        action = self.bom.with_user(self.worker).action_om_compare()
        wizard = self.env['om.mrp.bom.compare'].with_user(self.worker).browse(action['res_id'])
        self.assertEqual((wizard.old_bom_id, wizard.new_bom_id), (self.bom, third))
        self.assertIn('Leg', wizard.comparison)
        self.assertIn('Screw', wizard.comparison)
        wizard.old_bom_id = second
        self.assertNotIn('Screw', wizard.comparison)
