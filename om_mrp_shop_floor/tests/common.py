from odoo import Command
from odoo.tests import TransactionCase, new_test_user


class ShopFloorCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.operator = new_test_user(cls.env, 'sf_operator', 'mrp.group_mrp_user')
        cls.operator_2 = new_test_user(cls.env, 'sf_operator_2', 'mrp.group_mrp_user')
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.warehouse.manu_type_id.write({'create_backorder': 'ask', 'use_create_components_lots': False})
        cls.saw, cls.paint = cls.env['mrp.workcenter'].create([
            {'name': 'Saw', 'code': 'SAW', 'barcode': 'WC-SAW', 'costs_hour': 60},
            {'name': 'Paint', 'code': 'PAINT', 'costs_hour': 30},
        ])
        cls.shelf, cls.shelf_serial, cls.wood, cls.lacquer, cls.motor = cls.env['product.product'].create([
            {'name': 'Shelf', 'is_storable': True},
            {'name': 'Motor Shelf', 'is_storable': True, 'tracking': 'serial', 'barcode': '5901234123457'},
            {'name': 'Wood', 'is_storable': True, 'barcode': '4006381333931'},
            {'name': 'Lacquer', 'is_storable': True, 'tracking': 'lot', 'default_code': 'LACQ'},
            {'name': 'Motor', 'is_storable': True, 'tracking': 'serial'},
        ])
        cls.lot_a, cls.lot_b, cls.lot_empty = cls.env['stock.lot'].create([
            {'name': name, 'product_id': cls.lacquer.id} for name in ('LACQ-A', 'LACQ-B', 'LACQ-EMPTY')])
        cls.serials = cls.env['stock.lot'].create([
            {'name': f'MOT-{number}', 'product_id': cls.motor.id} for number in range(1, 5)])
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(cls.wood, cls.stock, 100)
        Quant._update_available_quantity(cls.lacquer, cls.stock, 8, lot_id=cls.lot_a)
        Quant._update_available_quantity(cls.lacquer, cls.stock, 50, lot_id=cls.lot_b)
        for serial in cls.serials:
            Quant._update_available_quantity(cls.motor, cls.stock, 1, lot_id=serial)

    @classmethod
    def _bom(cls, product, lines, operations=(), **vals):
        bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id,
            'product_qty': 1,
            'operation_ids': [Command.create({
                'name': name, 'workcenter_id': workcenter.id, 'time_cycle_manual': 10, 'sequence': index,
            }) for index, (name, workcenter) in enumerate(operations, 1)],
            **vals,
        })
        for component, qty, position in lines:
            cls.env['mrp.bom.line'].create({
                'bom_id': bom.id, 'product_id': component.id, 'product_qty': qty,
                'operation_id': bom.operation_ids[position].id if position is not None else False,
            })
        return bom

    @classmethod
    def _order(cls, bom, qty, product=None):
        production = cls.env['mrp.production'].create({
            'product_id': (product or bom.product_tmpl_id.product_variant_id).id, 'bom_id': bom.id, 'product_qty': qty})
        production.action_confirm()
        production.action_assign()
        return production

    def _floor(self, user=None):
        return self.env['om.mrp.shop.floor'].with_user(user or self.operator)

    def _call(self, method, job, *args, user=None, **kwargs):
        kind = 'wo' if job._name == 'mrp.workorder' else 'mo'
        return getattr(self._floor(user), method)(kind, job.id, *args, **kwargs)

    def _ok(self, method, job, *args, **kwargs):
        result = self._call(method, job, *args, **kwargs)
        self.assertNotIn(result['type'], ('error', 'ask'), result)
        return result

    def _error(self, method, job, *args, **kwargs):
        result = self._call(method, job, *args, **kwargs)
        self.assertEqual(result['type'], 'error', result)
        return result['message']
