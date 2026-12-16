import importlib.util
import json
import os
from datetime import datetime

from freezegun import freeze_time

from odoo import Command, fields
from odoo.fields import Domain
from odoo.tests import TransactionCase, new_test_user
from odoo.tools import file_open

MODULE = 'om_spreadsheet_stock'
DASHBOARD = f'{MODULE}.dashboard_warehouse_operations'
DASHBOARD_FILE = 'warehouse_operations_dashboard.json'
# 01:30 of 11 March in India, still 10 March in UTC
NOW = datetime(2026, 3, 10, 20, 0)


def built_files():
    """ :return: {file name: JSON} as the build script writes them today """
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'build_dashboards.py')
    spec = importlib.util.spec_from_file_location(f'{MODULE}_build_dashboards', path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script.build_files()


def shipped_file(file_name=DASHBOARD_FILE):
    with file_open(f'{MODULE}/data/files/{file_name}') as file:
        return json.load(file)


class WarehouseDashboardCase(TransactionCase):
    """ Two new companies, so that the figures are those of the transfers of the test only """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.startClassPatcher(freeze_time(NOW))
        cls.company = cls.env['res.company'].create({'name': 'Dashboard Company'})
        cls.other_company = cls.env['res.company'].create({'name': 'Other Dashboard Company'})
        Warehouse = cls.env['stock.warehouse']
        cls.warehouse = Warehouse.search([('company_id', '=', cls.company.id)], limit=1)
        cls.second = Warehouse.create({'name': 'Second', 'code': 'SEC', 'company_id': cls.company.id})
        cls.other = Warehouse.search([('company_id', '=', cls.other_company.id)], limit=1)
        # a backorder or not is told by the test, not asked
        (cls.warehouse | cls.second | cls.other).in_type_id.reservation_method = 'at_confirm'
        cls.supplier = cls.env.ref('stock.stock_location_suppliers')
        cls.customer = cls.env.ref('stock.stock_location_customers')
        cls.products = cls.env['product.product'].create([
            {'name': f'Dashboard Product {index}', 'is_storable': True} for index in range(3)
        ])
        cls.product = cls.products[0]
        cls.worker = new_test_user(
            cls.env, login='dashboard_worker', groups='stock.group_stock_user', tz='UTC',
            company_id=cls.company.id, company_ids=[Command.set([cls.company.id, cls.other_company.id])])
        cls.env = cls.env(context={**cls.env.context, 'allowed_company_ids': cls.company.ids, 'tz': 'UTC'})
        # as the browser gets it
        cls.snapshot = json.loads(
            cls.env.ref(DASHBOARD)._get_serialized_readonly_dashboard())['snapshot']

    def transfer(self, operation, quantity=5, scheduled=NOW, deadline=False, product=None, confirm=True, **values):
        """ :param operation: the operation type; its default locations are used """
        source = operation.default_location_src_id or self.supplier
        destination = operation.default_location_dest_id or self.customer
        if operation.code == 'incoming':
            source = self.supplier
        elif operation.code == 'outgoing':
            destination = self.customer
        product = product or self.product
        picking = self.env['stock.picking'].with_company(operation.company_id).create({
            'picking_type_id': operation.id,
            'location_id': source.id,
            'location_dest_id': destination.id,
            'scheduled_date': scheduled,
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom_qty': quantity, 'uom_id': product.uom_id.id,
                'location_id': source.id, 'location_dest_id': destination.id, 'company_id': operation.company_id.id,
                'date': scheduled, 'date_deadline': deadline,
            })],
            **values,
        })
        if confirm:
            picking.action_confirm()
            picking.action_assign()
        self.commit_messages()
        return picking

    def commit_messages(self):
        """ The messages about the changes, which the end of each request writes """
        self.env.flush_all()
        self.env.cr.precommit.run()

    def validate(self, picking, done=NOW, quantity=None, user=None, backorder=True):
        """ Validate the transfer at a given time, for a part of the quantity when asked """
        with freeze_time(done):
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty if quantity is None else quantity
                move.picked = True
            picking = picking.with_user(user or self.env.user).with_context(skip_backorder=True)
            if not backorder:
                picking = picking.with_context(picking_ids_not_to_backorder=picking.ids)
            picking.button_validate()
            self.commit_messages()
        self.assertEqual(picking.state, 'done')
        return self.env['stock.picking'].browse(picking.id)

    def stock(self, quantity, location=None, product=None, lot=None):
        self.env['stock.quant']._update_available_quantity(
            product or self.product, location or self.warehouse.lot_stock_id, quantity, lot_id=lot)

    def count(self, counted, location=None, product=None):
        """ Count a product: the recorded quantity becomes `counted` """
        location = location or self.warehouse.lot_stock_id
        product = product or self.product
        quant = self.env['stock.quant'].search(
            [('product_id', '=', product.id), ('location_id', '=', location.id)], limit=1)
        if not quant:
            quant = self.env['stock.quant'].with_context(inventory_mode=True).create(
                {'product_id': product.id, 'location_id': location.id})
        quant.inventory_quantity = counted
        quant._apply_inventory()

    def figure(self, name, measure='__count', group=None, filters=None, user=None, tz='UTC', companies=None):
        """ The value of a pivot of the dashboard, as the browser asks for it: the domain of the shipped file with
        the filters, read as a warehouse worker.

        :param group: the value of the column or row of the pivot
        :param filters: {filter label: ids, or (from, to)}"""
        pivot = next(pivot for pivot in self.snapshot['pivots'].values() if pivot['name'] == name)
        labels = {item['id']: item['label'] for item in self.snapshot['globalFilters']}
        domain = Domain(pivot['domain'])
        for filter_id, matching in pivot['fieldMatching'].items():
            selected = (filters or {}).get(labels[filter_id])
            if selected and matching['type'] == 'datetime':
                domain &= Domain(matching['chain'], '>=', selected[0]) & Domain(matching['chain'], '<=', selected[1])
            elif selected:
                domain &= Domain(matching['chain'], 'in', selected)
        model = self.env[pivot['model']].with_user(user or self.worker).with_context(
            tz=tz, allowed_company_ids=(companies or self.company).ids)
        if measure != '__count' and ':' not in measure:
            measure = f'{measure}:{model._fields[measure].aggregator}'
        groupby = [item['fieldName'] for item in pivot['rows'] + pivot['columns']]
        if group is None:
            return model._read_group(domain, [], [measure])[0][0]
        return dict(model._read_group(domain, groupby, [measure])).get(group, 0)

    def utc(self, text):
        return fields.Datetime.to_datetime(text)
