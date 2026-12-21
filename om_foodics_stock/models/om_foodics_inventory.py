from odoo import api, fields, models

# Foodics unit names and the Odoo unit they are
UOM_ALIASES = {
    'uom.product_uom_kgm': {'kg', 'kgs', 'kilo', 'kilos', 'kilogram', 'kilograms'},
    'uom.product_uom_gram': {'g', 'gm', 'gr', 'grm', 'gram', 'grams', 'gramme', 'grammes'},
    'uom.product_uom_litre': {'l', 'lt', 'ltr', 'liter', 'liters', 'litre', 'litres'},
    'uom.product_uom_lb': {'lb', 'lbs', 'pound', 'pounds'},
    'uom.product_uom_oz': {'oz', 'ounce', 'ounces'},
    'uom.product_uom_unit': {'unit', 'units', 'pc', 'pcs', 'piece', 'pieces', 'each', 'ea', 'item', 'items'},
    'uom.product_uom_dozen': {'dozen', 'dozens', 'dz'},
}
INVENTORY_COSTING_FIXED = 1


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    warehouse_ids = fields.One2many('om.foodics.warehouse', 'backend_id', string='Foodics Warehouses')
    stock_auto_import = fields.Boolean(
        string='Import the Stock Moves Every Day',
        help="The scheduled sync reads the closed inventory transactions and counts of Foodics (transfers, "
             "waste, production, purchases) and makes the same stock moves in Odoo. The stock levels are never "
             "set by it.")
    last_inventory_import = fields.Datetime(string='Inventory Items Imported On', readonly=True, copy=False)
    stock_updated_after = fields.Datetime(string='Stock Moves Read Up To', readonly=True, copy=False,
                                          help="The daily sync reads the transactions changed in Foodics after it.")
    stock_levels_at = fields.Datetime(string='Stock Levels Read On', readonly=True, copy=False,
                                      help="When the Foodics stock levels were read and set in Odoo: the "
                                           "transactions and counts posted before it are inside the levels, and "
                                           "are not imported.")
    stock_levels_date = fields.Date(string='Stock Levels Dated On', readonly=True, copy=False)
    inventory_item_count = fields.Integer(compute='_compute_stock_counts')
    stock_transaction_count = fields.Integer(compute='_compute_stock_counts')

    def _compute_stock_counts(self):
        def count(model):
            return {backend.id: n for backend, n in self.env[model]._read_group(
                [('backend_id', 'in', self.ids)], ['backend_id'], ['__count'])}
        items, transactions = count('om.foodics.inventory.item'), count('om.foodics.stock.transaction')
        for backend in self:
            backend.inventory_item_count = items.get(backend.id, 0)
            backend.stock_transaction_count = transactions.get(backend.id, 0)

    def action_open_inventory_items(self):
        return self._fdk_action('om.foodics.inventory.item', self.env._("Inventory Items"), 'list')

    def action_open_stock_transactions(self):
        return self._fdk_action('om.foodics.stock.transaction', self.env._("Stock Transactions"), 'list')

    # ------------------------------------------------------------------
    # Syncs, operations, switch step and report
    # ------------------------------------------------------------------

    @api.model
    def _connector_syncs(self):
        return super()._connector_syncs() + [
            {'key': 'stock', 'label': self.env._("Import the stock moves"), 'method': '_fdk_schedule_stock',
             'field': 'stock_auto_import', 'interval_number': 1, 'interval_type': 'days'},
        ]

    def _connector_operations(self):
        return super()._connector_operations() + [
            {'key': 'inventory', 'label': self.env._("Import the inventory items"),
             'help': self.env._("Inventory categories, items and warehouses.")},
            {'key': 'stock', 'label': self.env._("Import the stock moves"), 'supports_range': True,
             'help': self.env._("The closed inventory transactions and counts of the range (by business date), "
                                "or the ones changed since the last import.")},
            {'key': 'stock_levels', 'label': self.env._("Set the stock to the Foodics levels"),
             'help': self.env._("Reads the stock levels of every branch and warehouse now, and adjusts the Odoo "
                                "stock to them (dated on the cutover day in a switch, else today).")},
        ]

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        if key in ('inventory', 'stock', 'stock_levels'):
            self.ensure_one()
            self._fdk_check_active()
            if key == 'inventory':
                return self._fdk_enqueue_inventory()
            if key == 'stock_levels':
                return self._fdk_enqueue_stock_levels()
            payload = {}
            if date_from or date_to:
                start = date_from or date_to
                end = date_to or start
                payload = {'date_from': fields.Date.to_string(start), 'date_to': fields.Date.to_string(end)}
            return self._connector_enqueue('_connector_job_import_stock', payload,
                                           name=self.env._("Import the stock moves"))
        return super()._connector_run_operation(key, date_from=date_from, date_to=date_to, by=by)

    def _fdk_enqueue_inventory(self):
        return self._connector_enqueue_once('_connector_job_import_inventory',
                                            name=self.env._("Import the inventory items"))

    def _fdk_enqueue_stock_levels(self):
        return self._connector_enqueue_once('_connector_job_stock_levels',
                                            name=self.env._("Set the stock to the Foodics levels"))

    def _fdk_schedule_stock(self):
        jobs = self.env['om.connector.job']
        for backend in self.filtered(lambda b: b.mode != 'switched' and b.state == 'connected'):
            jobs |= backend._connector_enqueue_once('_connector_job_import_stock',
                                                    name=self.env._("Import the stock moves"))
        return jobs

    def action_import_inventory(self):
        self._fdk_check_active()
        for backend in self:
            backend._fdk_enqueue_inventory()
        return self._fdk_notify(self.env._("The inventory items import is queued."))

    def action_import_stock(self):
        self._fdk_check_active()
        for backend in self:
            backend._connector_enqueue_once('_connector_job_import_stock', name=self.env._("Import the stock moves"))
        return self._fdk_notify(self.env._("The stock moves import is queued."))

    def action_stock_levels(self):
        self._fdk_check_active()
        for backend in self:
            backend._fdk_stock_levels_date()
            backend._fdk_enqueue_stock_levels()
        return self._fdk_notify(self.env._("Reading the Foodics stock levels is queued."))

    def action_switch_stock(self):
        """ Switch step: the inventory items, then the stock of every branch and warehouse as Foodics
        counts it now, dated on the cutover day. """
        self._fdk_check_switch()
        return self.action_stock_levels()

    def _fdk_report_models(self):
        return super()._fdk_report_models() + ['om.foodics.inventory.category', 'om.foodics.inventory.item',
                                               'om.foodics.warehouse', 'om.foodics.stock.transaction']

    # ------------------------------------------------------------------
    # Inventory items, categories, warehouses
    # ------------------------------------------------------------------

    def _connector_job_import_inventory(self, job):
        return job.backend._fdk_import_inventory()

    def _fdk_import_inventory(self):
        self.ensure_one()
        self._fdk_check_active()
        client = self._fdk_client()
        for data in client.list('inventory_item_categories'):
            if not data.get('deleted_at'):
                self._fdk_inventory_category(data)
        self._fdk_import_warehouses()
        count = 0
        for data in client.list('inventory_items', {'include': 'category'}):
            if self._fdk_inventory_item(data):
                count += 1
        self._fdk_inventory_imported()
        self.with_context(om_foodics_switching=True).last_inventory_import = fields.Datetime.now()
        return self.env._("%(count)s inventory items imported", count=count)

    def _fdk_inventory_imported(self):
        """ Hook: the inventory items are imported (the bridges read the suppliers, the recipes). """

    def _fdk_inventory_category(self, data):
        if not data or not data.get('id'):
            return self.env['product.category']
        Binding = self.env['om.foodics.inventory.category']
        category = Binding._fdk_record(self, data['id'])
        name = data.get('name')
        if category:
            return category
        if not name:
            data = self._fdk_client().get(f"inventory_item_categories/{data['id']}") or {}
            name = data.get('name')
        if not name:
            return self.env['product.category']
        Category = self.env['product.category'].sudo()
        category = Category.search([('name', '=', name), ('parent_id', '=', False)], limit=1) \
            or Category.create({'name': name})
        Binding._connector_bind(self, data['id'], category, {'name': name, 'reference': data.get('reference')})
        return category

    def _fdk_import_warehouses(self):
        """ The Foodics warehouses (central kitchens, stores): linked to the Odoo warehouse of the same
        name, else a new warehouse. """
        Binding = self.env['om.foodics.warehouse'].with_context(active_test=False)
        for data in self._fdk_client().list('warehouses'):
            binding = Binding._connector_find(self, data['id'])
            vals = {'name': data.get('name') or data.get('reference') or data['id'],
                    'reference': data.get('reference'), 'deleted': bool(data.get('deleted_at'))}
            if binding:
                binding.write(vals)
                continue
            if data.get('deleted_at'):
                continue
            Binding.create({'backend_id': self.id, 'external_id': data['id'],
                            'record_id': self._fdk_warehouse(vals['name']).id, **vals})

    def _fdk_warehouse(self, name):
        Warehouse = self.env['stock.warehouse'].sudo()
        warehouse = Warehouse.search([('name', '=', name), ('company_id', '=', self.company_id.id)], limit=1)
        if warehouse:
            return warehouse
        codes = set(Warehouse.with_context(active_test=False).search(
            [('company_id', '=', self.company_id.id)]).mapped('code'))
        number = 1
        while f'FW{number}' in codes:
            number += 1
        return Warehouse.create({'name': name, 'code': f'FW{number}', 'company_id': self.company_id.id})

    def _fdk_uom(self, unit):
        """ The Odoo unit of a Foodics unit name (kg, gram, liter, piece...), or none. """
        name = (unit or '').strip()
        if not name:
            return self.env['uom.uom']
        for xmlid, aliases in UOM_ALIASES.items():
            if name.lower() in aliases:
                uom = self.env.ref(xmlid, raise_if_not_found=False)
                if uom:
                    return uom
        return self.env['uom.uom'].search([('name', '=ilike', name)], limit=1)

    def _fdk_inventory_item(self, data, fetch=False):
        """ The Odoo product of the Foodics inventory item ``data``: linked, found by SKU or barcode, or
        created as a product tracked in stock. """
        if not data or not data.get('id'):
            return self.env['product.product']
        Binding = self.env['om.foodics.inventory.item']
        binding = Binding._connector_find(self, data['id'])
        if binding.record_id and not fetch and not data.get('name'):
            return binding.record_id
        if fetch or not data.get('name') or 'storage_unit' not in data:
            data = self._fdk_client().get(f"inventory_items/{data['id']}", {'include': 'category'}) or data
        if not data.get('name') or (data.get('deleted_at') and not binding):
            return binding.record_id
        uom = binding.storage_uom_id or self._fdk_uom(data.get('storage_unit'))
        extra = {'name': data['name'], 'sku': data.get('sku'), 'storage_unit': data.get('storage_unit'),
                 'storage_uom_id': uom.id, 'ingredient_unit': data.get('ingredient_unit'),
                 'factor': float(data.get('storage_to_ingredient_factor') or 1.0)}
        product = binding.record_id
        if product:
            if binding.owned:
                product.sudo().write(self._fdk_inventory_values(data))
            Binding._connector_bind(self, data['id'], product, extra)
            return product
        product = self._fdk_find_product(data)
        if product:
            self._fdk_inventory_link(product, data)
            Binding._connector_bind(self, data['id'], product, extra)
            return product
        values = {**self._fdk_inventory_values(data), 'default_code': data.get('sku') or False, 'type': 'consu',
                  'is_storable': True, 'sale_ok': False, 'purchase_ok': True}
        if uom:
            values.update(uom_id=uom.id, uom_po_id=uom.id)
        if data.get('barcode') and not self.env['product.product'].sudo().with_context(active_test=False).search_count(
                [('barcode', '=', data['barcode'])], limit=1):
            values['barcode'] = data['barcode']
        product = self.env['product.product'].sudo().with_company(self.company_id).create(values)
        Binding._connector_bind(self, data['id'], product, {**extra, 'owned': True})
        return product

    def _fdk_inventory_values(self, data):
        """ The values of a product made for an inventory item, kept up to date with Foodics. """
        values = {'name': data['name']}
        category = self._fdk_inventory_category(data.get('category') or {})
        if category:
            values['categ_id'] = category.id
        if data.get('costing_method') == INVENTORY_COSTING_FIXED and data.get('cost') is not None:
            values['standard_price'] = float(data.get('cost') or 0.0)
        return values

    def _fdk_inventory_link(self, product, data):
        """ An Odoo product found by the SKU or barcode of an inventory item: tracked in stock when the
        Foodics import made it (a menu item that is also an inventory item); a product of the user is not
        changed, a mismatch says when it is not tracked. """
        if product.is_storable:
            return
        made = self.env['om.foodics.product'].search_count([
            ('backend_id', '=', self.id), ('record_id', '=', product.id), ('owned', '=', True)], limit=1)
        if made and product.type == 'consu':
            product.sudo().is_storable = True
            return
        self._fdk_mismatch('product', self.env._(
            "The inventory item %(item)s is linked to %(product)s, which is not tracked in stock: its stock "
            "moves are made, but Odoo keeps no quantity for it.", item=data.get('name'),
            product=product.display_name), product=product)
