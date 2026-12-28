from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestOmStockNegativeBatch(TransactionCase):

    def test_dialog_batch(self):
        warehouse = self.env['stock.warehouse'].create({'name': 'Batch Warehouse', 'code': 'BATCH'})
        stock = warehouse.lot_stock_id
        products = self.env['product.product'].create([
            {'name': name, 'is_storable': True, 'om_negative_policy': 'block'} for name in ('Desk', 'Chair')])
        self.env['stock.quant']._update_available_quantity(products[0], stock, 4)
        pickings = self.env['stock.picking'].create([{
            'picking_type_id': warehouse.out_type_id.id,
            'location_id': stock.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'move_ids': [Command.create({
                'name': product.name, 'product_id': product.id,
                'product_uom_qty': quantity, 'product_uom': product.uom_id.id,
                'location_id': stock.id, 'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            })],
        } for product, quantity in ((products[0], 3), (products[0], 3), (products[1], 1))])
        pickings.action_confirm()
        for move in pickings.move_ids:
            move.write({'quantity': move.product_uom_qty, 'picked': True})
        batch = self.env['stock.picking.batch'].create({'picking_ids': [Command.set(pickings.ids)]})
        batch.action_confirm()
        action = batch.with_context(om_negative_dialog=True).action_done()
        self.assertEqual(action['res_model'], 'om.stock.negative.check')
        check = self.env[action['res_model']].with_context(**action['context']).browse(action['res_id'])
        self.assertEqual(sorted(check.line_ids.mapped('quantity_missing')), [1, 2])
        action = check.action_validate_available()
        self.env[action['res_model']].with_context(**action['context']).create({}).process()
        self.assertEqual(pickings[:2].mapped('state'), ['done', 'done'])
        self.assertNotEqual(pickings[2].state, 'done')
        self.assertFalse(pickings[2].batch_id, "The transfer with nothing to send leaves the batch")
        self.assertEqual(sum(self.env['stock.quant'].search([
            ('product_id', '=', products[0].id), ('location_id', '=', stock.id)]).mapped('quantity')), 0)
