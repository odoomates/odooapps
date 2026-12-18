from odoo.fields import Command
from odoo.tests import tagged

from .common import PlmCommon


@tagged('post_install', '-at_install')
class TestWhereUsed(PlmCommon):

    def where_used(self, product):
        return [(level, line.bom_id) for level, line, _made in self.env['mrp.bom']._om_plm_where_used(product)]

    def test_levels(self):
        room, house = self.env['product.product'].create([{'name': 'Room'}, {'name': 'House'}])
        room_bom = self.make_bom(room, [(self.table, 1), (self.screw, 3)], type='phantom')
        house_bom = self.make_bom(house, [(room, 5)])
        self.assertEqual(self.where_used(self.leg), [(1, self.bom), (2, room_bom), (3, house_bom)])
        self.assertEqual(
            self.where_used(self.screw), [(1, room_bom), (1, self.bom), (2, house_bom), (2, room_bom)])
        # the proposals and the earlier revisions are not used
        new = self.make_revision()
        self.make_change(new)
        self.assertEqual(self.where_used(self.leg), [(1, new), (2, room_bom), (3, house_bom)])

        action = self.leg.product_tmpl_id.with_user(self.worker).env['om.mrp.where.used']._open_for(self.leg)
        lines = self.env['om.mrp.where.used.line'].with_user(self.worker).search(action['domain'])
        self.assertEqual(lines.mapped('level'), [1, 2, 3])
        self.assertEqual(lines[0].quantity, 4)

    def test_loop(self):
        """ A loop that got into the data does not run forever. """
        self.env.flush_all()
        bom = self.make_bom(self.top, [(self.leg, 1)])
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE mrp_bom_line SET product_id = %s WHERE bom_id = %s", (self.table.id, bom.id))
        self.env.invalidate_all()
        self.assertEqual(self.where_used(self.top), [(1, self.bom), (2, bom)])

    def test_variants(self):
        attribute = self.env['product.attribute'].create({
            'name': 'Color', 'value_ids': [Command.create({'name': name}) for name in ('Red', 'Blue')]})
        template = self.table.product_tmpl_id
        template.attribute_line_ids = [Command.create({
            'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})]
        red, blue = template.product_variant_ids
        self.line_of(self.bom, self.screw).bom_product_template_attribute_value_ids = \
            red.product_template_attribute_value_ids
        red_room, blue_room = self.env['product.product'].create([{'name': 'Red Room'}, {'name': 'Blue Room'}])
        red_room_bom = self.make_bom(red_room, [(red, 1)])
        self.make_bom(blue_room, [(blue, 1)])
        self.assertEqual(self.where_used(self.screw), [(1, self.bom), (2, red_room_bom)])
