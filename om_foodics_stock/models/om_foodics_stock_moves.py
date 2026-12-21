from datetime import datetime, time, timedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_is_zero

TRANSACTION_CLOSED = 4
COUNT_CLOSED = 2
# where the goods of each kind of transaction come from and go to: the branch ('here'), a supplier, a
# customer, the transit location between branches, the inventory loss, the production or the scrap location
ROUTES = {
    '1': ('supplier', 'here'),
    '2': ('here', 'transit'),
    '3': ('here', 'inventory'),
    '4': ('here', 'supplier'),
    '5': ('production', 'here'),
    '6': ('transit', 'here'),
    '7': ('here', 'production'),
    '8': ('here', 'customer'),
    '9': ('customer', 'here'),
    '10': ('here', 'scrap'),
    '11': ('transit', 'here'),
    '12': ('here', 'scrap'),
}
# the sales consume and return their ingredients in Odoo when the recipes are kits
ORDER_KINDS = {'8', '9'}
STOCK_INCLUDES = 'branch,items,reason,purchase_order,supplier'


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    # ------------------------------------------------------------------
    # Locations and moves
    # ------------------------------------------------------------------

    def _fdk_stock_location(self, foodics_id):
        """ The stock location of a Foodics branch (the one of its point of sale) or warehouse. """
        branch = self.branch_ids.filtered(lambda b: b.external_id == foodics_id)[:1]
        if branch:
            config = branch.record_id
            location = config.picking_type_id.default_location_src_id if config else self.env['stock.location']
            return location or branch.warehouse_id.lot_stock_id
        warehouse = self.env['om.foodics.warehouse']._fdk_record(self, foodics_id)
        return warehouse.lot_stock_id

    def _fdk_stock_locations(self):
        """ The Foodics branches and warehouses whose stock comes to Odoo: (foodics id, name, location). """
        result = []
        for branch in self.branch_ids.filtered('import_orders'):
            location = self._fdk_stock_location(branch.external_id)
            if location:
                result.append((branch.external_id, branch.name, location))
        for warehouse in self.warehouse_ids.filtered(lambda w: w.record_id and not w.deleted):
            result.append((warehouse.external_id, warehouse.name, warehouse.record_id.lot_stock_id))
        return result

    def _fdk_other_location(self, kind, product):
        company = self.company_id
        product = product.with_company(company)
        if kind == 'supplier':
            return self.env.ref('stock.stock_location_suppliers')
        if kind == 'customer':
            return self.env.ref('stock.stock_location_customers')
        if kind == 'transit':
            return company.internal_transit_location_id or product.property_stock_inventory
        if kind == 'production':
            return product.property_stock_production
        if kind == 'scrap':
            scrap = self.env['stock.location'].search([('scrap_location', '=', True),
                                                       ('company_id', 'in', [company.id, False])], limit=1)
            return scrap or product.property_stock_inventory
        return product.property_stock_inventory

    def _fdk_stock_datetime(self, day, start=False):
        """ The moment of the stock moves of the business day ``day``: its start (the levels of the
        cutover, before the first sale), else its middle, in UTC. """
        moment = datetime.combine(day, time.min if start else time(12))
        return moment - self._fdk_offset()

    def _fdk_stock_moves(self, lines, reference, day, inventory=False, start=False):
        """ Done stock moves dated on the business day ``day``: ``lines`` are tuples (product, quantity in
        the unit of the product, source, destination, unit price or None). """
        Move = self.env['stock.move'].sudo().with_company(self.company_id)
        vals_list = []
        for product, quantity, source, destination, price in lines:
            if float_is_zero(quantity, precision_rounding=product.uom_id.rounding) or source == destination:
                continue
            vals = {
                'reference': reference, 'origin': reference, 'product_id': product.id,
                'product_uom': product.uom_id.id, 'product_uom_qty': quantity, 'company_id': self.company_id.id,
                'location_id': source.id, 'location_dest_id': destination.id, 'is_inventory': inventory,
                'state': 'confirmed', 'picked': True,
                'move_line_ids': [Command.create({
                    'product_id': product.id, 'product_uom_id': product.uom_id.id, 'quantity': quantity,
                    'location_id': source.id, 'location_dest_id': destination.id,
                    'company_id': self.company_id.id})],
            }
            if inventory:
                vals['inventory_name'] = reference
            if price is not None:
                vals['price_unit'] = price
            vals_list.append(vals)
        if not vals_list:
            return Move
        moves = Move.with_context(inventory_mode=False).create(vals_list)
        moves.with_context(force_period_date=day)._action_done()
        moment = self._fdk_stock_datetime(day, start=start)
        moves.write({'date': moment})
        moves.move_line_ids.write({'date': moment})
        return moves

    def _fdk_item_product(self, item):
        """ The product and the link of a Foodics inventory item of a transaction (an object with an id). """
        Binding = self.env['om.foodics.inventory.item']
        binding = Binding._connector_find(self, item.get('id'))
        if not binding.record_id:
            self._fdk_inventory_item({'id': item['id']}, fetch=True)
            binding = Binding._connector_find(self, item.get('id'))
        return binding.record_id, binding

    # ------------------------------------------------------------------
    # Inventory transactions and counts
    # ------------------------------------------------------------------

    def _connector_job_import_stock(self, job):
        return job.backend._fdk_import_stock(job.payload or {})

    def _fdk_stock_includes(self):
        return STOCK_INCLUDES

    def _fdk_import_stock(self, payload=None):
        """ The closed inventory transactions and counts: of a range of business dates, else the ones
        changed in Foodics since the last import. """
        self.ensure_one()
        self._fdk_check_active()
        payload = payload or {}
        self._fdk_import_inventory()
        started = fields.Datetime.now()
        if payload.get('date_from'):
            start, end = fields.Date.to_date(payload['date_from']), fields.Date.to_date(payload['date_to'])
            params = {'filter[business_date_after]': fields.Date.to_string(start - timedelta(days=1)),
                      'filter[business_date_before]': fields.Date.to_string(end + timedelta(days=1))}
        else:
            start, end = self.start_date, None
            since = self.stock_updated_after or datetime.combine(self.start_date or fields.Date.today(), time.min)
            params = {'filter[updated_after]': fields.Datetime.to_string(since - timedelta(days=1))}
        client = self._fdk_client()
        done = 0
        for data in client.list('inventory_transactions', {**params, 'filter[status]': TRANSACTION_CLOSED,
                                                           'include': self._fdk_stock_includes()}):
            if self._fdk_stock_in_range(data, start, end) and self._fdk_stock_transaction(data):
                done += 1
        for data in client.list('inventory_counts', {**params, 'filter[status]': COUNT_CLOSED,
                                                     'include': 'branch,items'}):
            if self._fdk_stock_in_range(data, start, end) and self._fdk_stock_count(data):
                done += 1
        if not payload.get('date_from'):
            self.with_context(om_foodics_switching=True).stock_updated_after = started
        return self.env._("%(count)s stock transactions imported", count=done)

    @staticmethod
    def _fdk_stock_in_range(data, start, end):
        day = fields.Date.to_date(data.get('business_date')) if data.get('business_date') else None
        if not day:
            return False
        return (not start or day >= start) and (not end or day <= end)

    def _fdk_stock_kits(self):
        """ The sales consume their ingredients in Odoo (the recipes are kits): the Foodics consumption
        of the orders is then not imported. The manufacturing bridge says so. """
        return False

    def _fdk_stock_skip(self, data):
        """ Why the closed Foodics transaction ``data`` makes no stock move in Odoo, or ''. """
        kind = str(data.get('type'))
        if kind not in ROUTES:
            return self.env._("Not a stock movement.")
        if kind in ORDER_KINDS and self._fdk_stock_kits():
            return self.env._("The Odoo sales consume the recipes.")
        posted = self._fdk_datetime(data.get('posted_at') or data.get('updated_at'))
        if self.stock_levels_at and posted and posted <= self.stock_levels_at:
            return self.env._("Inside the stock levels read on %(date)s.",
                              date=fields.Datetime.to_string(self.stock_levels_at))
        return ''

    def _fdk_stock_handled(self, data):
        """ Hook: a bridge imports the transaction ``data`` itself (the purchases): it gives a done stock
        transaction link, or nothing. """
        return self.env['om.foodics.stock.transaction']

    def _fdk_stock_transaction(self, data):
        """ The stock moves of a closed Foodics inventory transaction, once. """
        Binding = self.env['om.foodics.stock.transaction']
        if not data.get('id') or Binding._connector_find(self, data['id']):
            return Binding
        if data.get('status') and data.get('status') != TRANSACTION_CLOSED:
            return Binding
        reason = self._fdk_stock_skip(data)
        if reason:
            return Binding
        handled = self._fdk_stock_handled(data)
        if handled:
            return handled
        kind = str(data['type'])
        location_id = (data.get('branch') or {}).get('id')
        location = self._fdk_stock_location(location_id)
        reference = self._fdk_stock_reference(data)
        values = {'name': reference, 'kind': kind, 'business_date': data.get('business_date'),
                  'location_name': self._fdk_stock_location_name(data)}
        if not location:
            return self._fdk_stock_skipped(data['id'], values, self.env._(
                "The branch or warehouse %(id)s has no stock location in Odoo.", id=location_id))
        source_kind, destination_kind = ROUTES[kind]
        lines = []
        for item in data.get('items') or []:
            product, binding = self._fdk_item_product(item)
            if not product:
                self._fdk_mismatch('product', self.env._(
                    "%(reference)s: the inventory item %(id)s is not in Odoo; its quantity is not moved.",
                    reference=reference, id=item.get('id')), reference=reference)
                continue
            quantity = float((item.get('pivot') or {}).get('quantity') or 0.0)
            source = location if source_kind == 'here' else self._fdk_other_location(source_kind, product)
            destination = location if destination_kind == 'here' \
                else self._fdk_other_location(destination_kind, product)
            if quantity < 0:
                source, destination = destination, source
            lines.append((product, binding._fdk_quantity(abs(quantity), product), source, destination, None))
        day = fields.Date.to_date(data['business_date'])
        moves = self._fdk_stock_moves(lines, reference, day)
        return Binding.create({'backend_id': self.id, 'external_id': data['id'],
                               'move_ids': [Command.set(moves.ids)], 'sync_date': fields.Datetime.now(), **values})

    def _fdk_stock_location_name(self, data):
        """ The name of the branch or warehouse of a Foodics transaction or count. """
        branch = data.get('branch') or {}
        foodics_id = branch.get('id')
        known = self.branch_ids.filtered(lambda b: b.external_id == foodics_id)[:1] \
            or self.warehouse_ids.filtered(lambda w: w.external_id == foodics_id)[:1]
        return known.name or branch.get('name') or foodics_id

    def _fdk_stock_reference(self, data):
        reference = data.get('reference') or data['id']
        reason = (data.get('reason') or {}).get('name')
        label = f"Foodics {reference}"
        return f"{label} ({reason})" if reason else label

    def _fdk_stock_skipped(self, external_id, values, note):
        self._fdk_mismatch('other', note, reference=values.get('name'))
        return self.env['om.foodics.stock.transaction'].create({
            'backend_id': self.id, 'external_id': external_id, 'state': 'skipped', 'note': note,
            'sync_date': fields.Datetime.now(), **values})

    def _fdk_stock_count(self, data):
        """ A closed Foodics inventory count: the variance of each item counted, as an inventory
        adjustment dated on its business day, once. """
        Binding = self.env['om.foodics.stock.transaction']
        external_id = f"count:{data.get('id')}"
        if not data.get('id') or Binding._connector_find(self, external_id):
            return Binding
        posted = self._fdk_datetime(data.get('updated_at'))
        if self.stock_levels_at and posted and posted <= self.stock_levels_at:
            return Binding
        location_id = (data.get('branch') or {}).get('id')
        location = self._fdk_stock_location(location_id)
        reference = f"Foodics {data.get('reference') or data['id']}"
        values = {'name': reference, 'kind': 'count', 'business_date': data.get('business_date'),
                  'location_name': self._fdk_stock_location_name(data)}
        if not location:
            return self._fdk_stock_skipped(external_id, values, self.env._(
                "The branch or warehouse %(id)s has no stock location in Odoo.", id=location_id))
        lines = []
        for item in data.get('items') or []:
            product, binding = self._fdk_item_product(item)
            variance = float((item.get('pivot') or {}).get('variance_quantity') or 0.0)
            if not product or not variance:
                continue
            loss = self._fdk_other_location('inventory', product)
            quantity = binding._fdk_quantity(abs(variance), product)
            lines.append((product, quantity, loss, location, None) if variance > 0
                         else (product, quantity, location, loss, None))
        moves = self._fdk_stock_moves(lines, reference, fields.Date.to_date(data['business_date']), inventory=True)
        return Binding.create({'backend_id': self.id, 'external_id': external_id,
                               'move_ids': [Command.set(moves.ids)], 'sync_date': fields.Datetime.now(), **values})

    # ------------------------------------------------------------------
    # Stock levels: the opening stock of a switch
    # ------------------------------------------------------------------

    def _fdk_stock_levels_date(self):
        """ The day the stock levels are dated on: the cutover day of a switch (not in the future), else
        today. """
        self.ensure_one()
        today = self._fdk_today()
        if self.mode != 'switch':
            return today
        if not self.cutover_date:
            raise UserError(self.env._("Set the cutover day first: the opening stock is dated on it."))
        if self.cutover_date > today:
            raise UserError(self.env._(
                "The cutover day %(date)s is to come: read the stock levels on that day, once selling on Foodics "
                "stopped.", date=fields.Date.to_string(self.cutover_date)))
        return self.cutover_date

    def _connector_job_stock_levels(self, job):
        return job.backend._fdk_import_stock_levels()

    def _fdk_import_stock_levels(self):
        """ The stock of every branch and warehouse as Foodics counts it now: the Odoo stock is adjusted
        to it, dated on the cutover day (or today). Run again, it only adjusts what changed. Branches that
        share an Odoo location add up. """
        self.ensure_one()
        self._fdk_check_active()
        day = self._fdk_stock_levels_date()
        self._fdk_import_inventory()
        read_at = fields.Datetime.now()
        client = self._fdk_client()
        targets, names = {}, {}
        for foodics_id, name, location in self._fdk_stock_locations():
            names.setdefault(location, []).append(name)
            for level in client.list(f'inventory_levels/{foodics_id}'):
                product, binding = self._fdk_item_product(level)
                if not product:
                    continue
                pivot = level.get('pivot') or {}
                target = targets.setdefault(location, {}).setdefault(product, [0.0, None])
                target[0] += binding._fdk_quantity(float(pivot.get('quantity') or 0.0), product)
                if pivot.get('cost_per_unit') is not None:
                    target[1] = binding._fdk_price(float(pivot['cost_per_unit']), product)
        Binding = self.env['om.foodics.stock.transaction']
        count = 0
        for location, products in targets.items():
            name = ', '.join(names[location])
            reference = self.env._("Foodics stock levels of %(location)s", location=name)
            moves = self._fdk_stock_moves(self._fdk_level_lines(products, location), reference, day,
                                          inventory=True, start=True)
            if moves:
                Binding.create({
                    'backend_id': self.id, 'name': reference,
                    'external_id': f"levels:{location.id}:{moves[:1].id}",
                    'kind': 'levels', 'business_date': day, 'location_name': name,
                    'move_ids': [Command.set(moves.ids)], 'sync_date': read_at})
                count += len(moves)
        self.with_context(om_foodics_switching=True).write({'stock_levels_at': read_at, 'stock_levels_date': day})
        return self.env._("%(count)s stock quantities adjusted", count=count)

    def _fdk_level_lines(self, products, location):
        """ The moves that bring the stock of ``location`` to the Foodics levels: ``products`` maps each
        product to its level (in its unit) and its unit cost. """
        lines = []
        for product, (target, price) in products.items():
            difference = target - product.with_context(location=location.id).qty_available
            loss = self._fdk_other_location('inventory', product)
            if difference > 0:
                lines.append((product, difference, loss, location, price))
            elif difference < 0:
                lines.append((product, -difference, location, loss, None))
        return lines
