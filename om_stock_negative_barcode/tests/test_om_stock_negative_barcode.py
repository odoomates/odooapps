from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestOmStockNegativeBarcode(TransactionCase):

    def test_validate_opens_the_dialog(self):
        product = self.env['product.product'].create({
            'name': 'Desk', 'is_storable': True, 'om_negative_policy': 'warn'})
        picking_type = self.env.ref('stock.warehouse0').out_type_id
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'move_ids': [Command.create({
                'name': product.name, 'product_id': product.id, 'product_uom_qty': 2, 'product_uom': product.uom_id.id,
                'location_id': picking_type.default_location_src_id.id,
                'location_dest_id': picking_type.default_location_dest_id.id,
            })],
        })
        picking.action_confirm()
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        Barcode = self.env['om.stock.barcode']
        action = Barcode.picking_validate(picking.id)['action']
        self.assertEqual(action['res_model'], 'om.stock.negative.check')
        check = self.env[action['res_model']].with_context(**action['context']).browse(action['res_id'])
        check.action_continue()
        self.assertTrue(Barcode.picking_result(picking.id)['done'])
