from datetime import UTC, datetime, time

import pytz

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools import SQL, float_round

PAGE = 60

# The orders a transfer can come from, by the apps installed: a path is used only when its fields exist.
ORDER_PATHS = ('sale_id', 'purchase_id', 'pos_order_id', 'repair_ids', 'group_id.mrp_production_ids')


class DeskQuestion(Exception):
    """The validation opened a window: it is undone, the transfer waits for its own screen."""


class DeskAnswer(Exception):
    """A question for the desk before anything is saved: what was done so far is undone."""


class OmStockBarcode(models.AbstractModel):
    """The Warehouse Desk: the desktop screen on the same server methods as the Barcode app."""

    _inherit = 'om.stock.barcode'

    # ------------------------------------------------------------------
    # Screen data
    # ------------------------------------------------------------------

    @api.model
    def desk_open(self):
        self.env['stock.picking'].check_access('create')
        picking_types = self.env['stock.picking.type'].search(
            [('code', 'in', ('internal', 'incoming', 'outgoing')), ('company_id', 'in', self.env.companies.ids)],
            order='sequence, id')
        categories = self.env['product.category'].search([], limit=1000).sorted('complete_name')
        return {
            'operations': [{
                'id': picking_type.id,
                'name': picking_type.name,
                'code': picking_type.code,
                'warehouse': picking_type.warehouse_id.name or '',
                'source': self._desk_location(picking_type.default_location_src_id),
                'dest': self._desk_location(picking_type.default_location_dest_id),
                'lots': picking_type.use_create_lots or picking_type.use_existing_lots,
                'create_lots': picking_type.use_create_lots,
            } for picking_type in picking_types],
            'categories': [{'id': category.id, 'name': category.complete_name} for category in categories],
            'settings': self._settings(),
        }

    @api.model
    def _desk_location(self, location):
        return dict(self._loc(location), internal=location.usage in ('internal', 'transit')) if location else False

    @api.model
    def desk_locations(self, search=''):
        domain = [('usage', 'in', ('internal', 'transit')), ('company_id', 'in', self.env.companies.ids + [False])]
        if search:
            domain = expression.AND([domain, ['|', ('complete_name', 'ilike', search), ('barcode', '=', search)]])
        locations = self.env['stock.location'].search(domain, order='complete_name', limit=30)
        return [self._desk_location(location) for location in locations]

    @api.model
    def desk_partners(self, search=''):
        partners = self.env['res.partner'].search(
            expression.AND([[('display_name', 'ilike', search or '')], self._company_domain()]), limit=20)
        return [{'id': partner.id, 'name': partner.display_name} for partner in partners]

    @api.model
    def _desk_stock_domain(self, location_id):
        domain = [('location_id.usage', 'in', ('internal', 'transit')), ('company_id', 'in', self.env.companies.ids)]
        return domain + [('location_id', 'child_of', location_id)] if location_id else domain

    @api.model
    def _desk_figures(self, products, location_id):
        """On hand, reserved and free of each product in a location, in one query."""
        groups = self.env['stock.quant']._read_group(
            self._desk_stock_domain(location_id) + [('product_id', 'in', products.ids)],
            ['product_id'], ['quantity:sum', 'reserved_quantity:sum'])
        figures = {product.id: (quantity, reserved) for product, quantity, reserved in groups}
        result = {}
        for product in products:
            quantity, reserved = figures.get(product.id, (0.0, 0.0))
            result[product.id] = {
                'storable': product.is_storable,
                'on_hand': self._qty(quantity, product.uom_id),
                'reserved': self._qty(reserved, product.uom_id),
                'free': self._qty(quantity - reserved, product.uom_id),
            }
        return result

    @api.model
    def _desk_product_rows(self, products, location_id):
        figures = self._desk_figures(products, location_id)
        return [{
            **self._product_data(product),
            **figures[product.id],
            'image': f'/web/image/product.product/{product.id}/image_128'
                     f'?unique={int(product.write_date.timestamp()) if product.write_date else 0}',
        } for product in products]

    @api.model
    def desk_products(self, search='', category_id=False, location_id=False, in_stock=False, offset=0):
        """One page of the grid."""
        domain = expression.AND([[('type', '=', 'consu')], self._company_domain()])
        if search:
            domain = expression.AND([domain, [
                '|', '|', ('name', 'ilike', search), ('default_code', 'ilike', search), ('barcode', 'ilike', search)]])
        if category_id:
            domain = expression.AND([domain, [('categ_id', 'child_of', category_id)]])
        if in_stock:
            stock = self.env['stock.quant']._search(
                self._desk_stock_domain(location_id) + [('quantity', '>', 0)])
            domain = expression.AND([domain, [
                ('id', 'in', stock.subselect(SQL.identifier(stock.table, 'product_id')))]])
        products = self.env['product.product'].search(domain, offset=offset, limit=PAGE + 1)
        return {
            'products': self._desk_product_rows(products[:PAGE], location_id),
            'more': len(products) > PAGE,
        }

    @api.model
    def desk_refresh(self, product_ids, location_id=False):
        """Fresh figures of the products on the screen."""
        products = self.env['product.product'].browse(product_ids).exists()
        products.check_access('read')
        return self._desk_figures(products, location_id)

    @api.model
    def desk_stock(self, product_id):
        """Where a product is, and who holds it."""
        product = self.env['product.product'].browse(product_id).exists()
        quants = self._internal_quants([('product_id', '=', product.id)])
        holders = self.env['stock.move.line'].search(
            [('product_id', '=', product.id), ('state', 'in', ('assigned', 'partially_available')),
             ('quantity', '>', 0), ('picking_id', '!=', False),
             ('location_id.usage', 'in', ('internal', 'transit'))], order='date, id', limit=50)
        return {
            **self._desk_product_rows(product, False)[0],
            'quants': [dict(row, free=self._qty(quant.quantity - quant.reserved_quantity, quant.product_uom_id))
                       for row, quant in zip(self._quant_rows(quants), quants, strict=True)],
            'holders': [{
                'id': line.picking_id.id,
                'name': line.picking_id.name,
                'partner': line.picking_id.partner_id.display_name or '',
                'location': line.location_id.complete_name,
                'lot': line.lot_id.name or '',
                'quantity': self._qty(line.quantity, line.product_uom_id),
                'uom': line.product_uom_id.name,
            } for line in holders],
        }

    @api.model
    def desk_lots(self, product_id, location_id=False):
        """Lots of a product with free stock in a location, the first to expire or to come in first."""
        groups = self.env['stock.quant']._read_group(
            self._desk_stock_domain(location_id) + [('product_id', '=', product_id), ('lot_id', '!=', False)],
            ['lot_id'], ['quantity:sum', 'reserved_quantity:sum'])
        rows = []
        for lot, quantity, reserved in groups:
            uom = lot.product_id.uom_id
            if self._uom_compare(uom, quantity, reserved) > 0:
                expiry = lot['expiration_date'] if 'expiration_date' in lot._fields else False
                rows.append({
                    'id': lot.id,
                    'name': lot.name,
                    'free': self._qty(quantity - reserved, uom),
                    'expiry': fields.Datetime.to_string(expiry) if expiry else '',
                })
        rows.sort(key=lambda row: (row['expiry'] or '9999', row['id']))
        return rows[:200]

    @api.model
    def desk_scan(self, barcode, location_id=False):
        """What a scan means on the desk: a product or a lot for the transfer, a location, an operation, a ready
        transfer."""
        res = self._resolve(barcode)
        if res.get('picking_type'):
            return {'kind': 'operation', 'id': res['picking_type'].id}
        if res.get('picking'):
            return self._desk_scan_picking(res['picking'])
        product, lot_name = res.get('product'), self._clean_lot_name(res.get('lot_name'))
        if not product and res.get('lots'):
            if len(res['lots'].product_id) > 1:
                return self._feedback('warning', self.env._(
                    "Several products have the lot %s: scan the product first.", res['lot_name']))
            product = res['lots'].product_id
        if product:
            if product.type != 'consu':
                return self._feedback('error', self.env._(
                    "%s is not a product kept in stock.", product.display_name))
            return {'kind': 'product', 'product': self._desk_product_rows(product, location_id)[0],
                    'qty': res.get('qty') or 1.0, 'lot_name': lot_name}
        if res.get('location'):
            if res['location'].usage not in ('internal', 'transit'):
                return self._feedback('error', self.env._(
                    "%s is not an internal location.", res['location'].complete_name))
            return {'kind': 'location', 'location': self._desk_location(res['location'])}
        return self._desk_scan_origin(res['barcode']) or self._feedback(
            'error', self.env._("Unknown barcode: %s", barcode))

    @api.model
    def _desk_scan_origin(self, barcode):
        """The number of a purchase or a sale: the receipt or the delivery made for it."""
        orders = self.env['stock.picking'].search(expression.AND([
            self._desk_order_domain(), self._desk_order_ref_domain('=', barcode)]), limit=2) if barcode else False
        if not orders:
            return False
        if len(orders) == 1:
            return self._desk_scan_picking(orders)
        return {'kind': 'origin', 'origin': barcode}

    @api.model
    def _desk_scan_picking(self, picking):
        return {
            'kind': 'picking',
            'name': picking.name,
            'id': picking.id,
            'picking_type_id': picking.picking_type_id.id,
            'code': picking.picking_type_code,
            'open': picking.state in ('confirmed', 'waiting', 'assigned'),
        }

    # ------------------------------------------------------------------
    # Quick transfer
    # ------------------------------------------------------------------

    @api.model
    def _desk_prepare(self, vals):
        """The checked values of a quick transfer."""
        picking_type = self.env['stock.picking.type'].browse(vals.get('picking_type_id')).exists()
        if not picking_type or picking_type.code not in ('internal', 'incoming', 'outgoing'):
            raise UserError(self.env._("Choose an operation."))
        picking_type.check_access('read')
        Location = self.env['stock.location']
        source, dest = picking_type.default_location_src_id, picking_type.default_location_dest_id
        # The place outside the warehouse is the one of the operation.
        if picking_type.code != 'incoming':
            source = Location.browse(vals.get('location_id')).exists() or source
        if picking_type.code != 'outgoing':
            dest = Location.browse(vals.get('location_dest_id')).exists() or dest
        (source + dest).check_access('read')
        for location in (source, dest):
            if location.usage == 'view':
                raise UserError(self.env._("%s is a view location: choose a location where products are stored.",
                                           location.complete_name))
        if source == dest:
            raise UserError(self.env._("The source and the destination are the same location."))
        lines = []
        for row in vals.get('lines') or []:
            product = self.env['product.product'].browse(row.get('product_id')).exists()
            qty = float_round(float(row.get('qty') or 0), precision_rounding=product.uom_id.rounding) if product else 0
            if not product or qty <= 0:
                raise UserError(self.env._("Enter a quantity for each product."))
            lot_name = ''
            if product.tracking in ('lot', 'serial') and (
                    picking_type.use_create_lots or picking_type.use_existing_lots):
                lot_name = self._clean_lot_name(row.get('lot_name'))
            if lot_name and product.tracking == 'serial' and qty != 1:
                raise UserError(self.env._("A serial number is for one unit only."))
            lot = self.env['stock.lot']
            if lot_name:
                lot = lot.search([('name', '=', lot_name), ('product_id', '=', product.id),
                                  ('company_id', 'in', [picking_type.company_id.id, False])], limit=1)
                if not lot and (source.usage in ('internal', 'transit') or not picking_type.use_create_lots):
                    raise UserError(self.env._("Lot or serial number %(lot)s does not exist for %(product)s.",
                                               lot=lot_name, product=product.display_name))
            lines.append({'product': product, 'qty': qty, 'lot': lot, 'lot_name': lot_name})
        if not lines:
            raise UserError(self.env._("Add some products first."))
        names = [(line['product'], line['lot_name']) for line in lines
                 if line['product'].tracking == 'serial' and line['lot_name']]
        if len(names) != len(set(names)):
            raise UserError(self.env._("A serial number is in the list twice."))
        partner = self.env['res.partner'].browse(vals.get('partner_id') or []).exists()
        return {'picking_type': picking_type, 'source': source, 'dest': dest, 'partner': partner, 'lines': lines}

    @api.model
    def _desk_missing(self, data):
        """The lines the source cannot give from its free stock: [{line, on_hand, free}]. Lines of one product share
        its stock."""
        if data['source'].usage not in ('internal', 'transit'):
            return []
        products = self.env['product.product'].browse(
            {line['product'].id for line in data['lines'] if line['product'].is_storable})
        domain = self._desk_stock_domain(data['source'].id) + [('product_id', 'in', products.ids)]
        # Two users who move the same goods wait for each other: the engine skips a stock line locked by somebody
        # else and makes a second, negative one. The one that waited is run again on the new stock.
        query = self.env['stock.quant'].sudo()._search(domain, order='id')
        self.env.execute_query(SQL('%s FOR NO KEY UPDATE', query.select()))
        stock = {}
        for product, lot, quantity, reserved in self.env['stock.quant']._read_group(
                domain, ['product_id', 'lot_id'], ['quantity:sum', 'reserved_quantity:sum']):
            stock[product, lot] = [quantity, quantity - reserved]
        missing = []
        # The lines with a lot first: the others take what these leave.
        for line in sorted(data['lines'], key=lambda line: not line['lot']):
            product = line['product']
            if not product.is_storable:
                continue
            keys = [key for key in stock if key[0] == product and (not line['lot'] or key[1] == line['lot'])]
            on_hand = sum(stock[key][0] for key in keys)
            free = max(sum(stock[key][1] for key in keys), 0.0)
            left = line['qty']
            for key in keys:
                taken = min(max(stock[key][1], 0.0), left)
                stock[key][1] -= taken
                left -= taken
            if self._uom_compare(product.uom_id, line['qty'], free) > 0:
                missing.append({'line': line, 'on_hand': on_hand, 'free': free})
        return missing

    @api.model
    def desk_transfer(self, vals, shortage='ask', extra='ask', backorder='ask'):
        """Validate a transfer: with ``picking_id`` the open receipt or delivery of an order, with the quantities set
        on its own lines, else a new transfer. ``shortage``: 'ask' sends back what is missing and does nothing,
        'available' moves what is free, 'all' moves everything, as a user who types the quantities in Inventory.
        ``extra``: 'ask' sends back the products the order does not expect, 'add' takes them. ``backorder``: 'ask'
        sends back what is left of the order, 'yes' keeps it as a backorder, 'no' cancels it."""
        order = False
        try:
            with self.env.cr.savepoint():
                if vals.get('picking_id'):
                    order = self._desk_order(vals['picking_id'])
                    data = self._desk_order_prepare(order, vals, extra)
                else:
                    data = self._desk_prepare(vals)
                self._desk_shortage(data, shortage)
                if order:
                    picking = self._desk_order_fill(order, data, force=shortage == 'all')
                    action = self._desk_order_validate(picking, backorder)
                else:
                    picking = self._desk_create(data, force=shortage == 'all')
                    # om_negative_dialog: with the negative stock app, its dialog instead of a refusal
                    action = picking.with_context(om_negative_dialog=True).button_validate()
        except DeskAnswer as answer:
            return answer.args[0]
        except UserError as error:
            return self._feedback('error', str(error.args[0]))
        result = self.desk_result(picking.id)
        if isinstance(action, dict):
            result['action'] = action
        return result

    @api.model
    def _desk_shortage(self, data, shortage):
        """Not enough free stock: 'ask' sends back what is missing, 'available' keeps what is free."""
        missing = self._desk_missing(data)
        if missing and shortage == 'ask':
            raise DeskAnswer({'missing': [{
                'product': row['line']['product'].display_name,
                'lot': row['line']['lot_name'],
                'uom': row['line']['product'].uom_id.name,
                'asked': row['line']['qty'],
                'on_hand': self._qty(row['on_hand'], row['line']['product'].uom_id),
                'free': self._qty(row['free'], row['line']['product'].uom_id),
            } for row in missing]})
        if missing and shortage == 'available':
            for row in missing:
                row['line']['qty'] = float_round(
                    row['free'], precision_rounding=row['line']['product'].uom_id.rounding, rounding_method='DOWN')
            data['lines'] = [line for line in data['lines'] if line['qty'] > 0]
            if not data['lines']:
                raise UserError(self.env._("Nothing is free in %s.", data['source'].complete_name))

    @api.model
    def _desk_create(self, data, force=False):
        """The transfer with its quantities set, ready to validate."""
        source, dest = data['source'], data['dest']
        demand = {}
        for line in data['lines']:
            demand[line['product']] = demand.get(line['product'], 0.0) + line['qty']
        picking = self.env['stock.picking'].create({
            'picking_type_id': data['picking_type'].id,
            'partner_id': data['partner'].id,
            'location_id': source.id,
            'location_dest_id': dest.id,
            'user_id': self.env.uid,
            'move_ids': [Command.create({
                'name': product.display_name,
                'product_id': product.id,
                'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': source.id,
                'location_dest_id': dest.id,
            }) for product, qty in demand.items()],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            lots = [line for line in data['lines'] if line['product'] == move.product_id and line['lot_name']]
            if lots:
                move._do_unreserve()
                for line in lots:
                    self._desk_lot_lines(move, line)
        picking.action_assign()
        for move in picking.move_ids:
            if self._uom_compare(move.product_uom, move.quantity, move.product_uom_qty) < 0:
                if not force:
                    raise UserError(self.env._(
                        "The stock of %s changed in the meantime: check the quantities and try again.",
                        move.product_id.display_name))
                move.quantity = move.product_uom_qty
        picking.move_ids.picked = True
        return picking

    @api.model
    def _desk_lot_lines(self, move, line):
        """Move lines for a chosen lot, from the places where it is free."""
        left, product = line['qty'], move.product_id
        vals = {
            'move_id': move.id,
            'picking_id': move.picking_id.id,
            'product_id': product.id,
            'product_uom_id': product.uom_id.id,
            'lot_id': line['lot'].id,
            'lot_name': False if line['lot'] else line['lot_name'],
            'location_dest_id': move.location_dest_id.id,
        }
        rows = []
        if move.location_id.usage in ('internal', 'transit') and product.is_storable:
            quants = self.env['stock.quant'].search(
                self._desk_stock_domain(move.location_id.id) + [('lot_id', '=', line['lot'].id)])
            for quant in quants:
                taken = min(quant.quantity - quant.reserved_quantity, left)
                if self._uom_compare(product.uom_id, taken, 0) > 0:
                    rows.append(dict(vals, quantity=taken, location_id=quant.location_id.id,
                                     package_id=quant.package_id.id, owner_id=quant.owner_id.id))
                    left -= taken
        if self._uom_compare(product.uom_id, left, 0) > 0:
            rows.append(dict(vals, quantity=left, location_id=move.location_id.id))
        self.env['stock.move.line'].create(rows)._apply_putaway_strategy()

    @api.model
    def desk_result(self, picking_id):
        picking = self.env['stock.picking'].browse(picking_id).exists()
        if not picking:
            return self._feedback('error', self.env._("This transfer does not exist anymore."))
        picking.check_access('read')
        if picking.state != 'done':
            return self._feedback('info', self.env._("%s is not validated yet.", picking.name),
                                  picking_id=picking.id, done=False)
        message = self.env._("%s is done.", picking.name)
        if picking.backorder_ids:
            message = self.env._("%(picking)s is done. Backorder: %(backorders)s.", picking=picking.name,
                                 backorders=', '.join(picking.backorder_ids.mapped('name')))
        return self._feedback('success', message, picking_id=picking.id, name=picking.name, done=True, sound='done')

    # ------------------------------------------------------------------
    # Receipts and deliveries of an order
    # ------------------------------------------------------------------

    @api.model
    def _desk_order_domain(self):
        """The open receipts and deliveries, of an order or not."""
        return [('state', 'in', ('confirmed', 'waiting', 'assigned')),
                ('company_id', 'in', self.env.companies.ids),
                ('picking_type_id.code', 'in', ('incoming', 'outgoing'))]

    @api.model
    def _desk_order_paths(self):
        """The order paths of ORDER_PATHS whose fields exist on the transfers, with the model of their orders."""
        paths = []
        for path in ORDER_PATHS:
            model = self.env['stock.picking']
            for name in path.split('.'):
                field = model._fields.get(name)
                if not field or not field.relational:
                    break
                model = self.env[field.comodel_name]
            else:
                paths.append((path, model))
        return paths

    @api.model
    def _desk_order_ref_domain(self, operator, value):
        """The transfers whose source document, or the number of one of their orders, matches. The orders are
        searched as superuser: a warehouse user may scan the number of an order they cannot open."""
        domains = [[('origin', operator, value)]]
        for path, model in self._desk_order_paths():
            orders = model.sudo()._search([(model._rec_name or 'display_name', operator, value)])
            domains.append([('id', 'in', self.env['stock.picking'].sudo()._search([(path, 'in', orders)]))])
        return expression.OR(domains)

    @api.model
    def _desk_order_ref(self, picking):
        """The numbers of the orders of a transfer (sale, purchase, POS, repair, manufacturing), else its source
        document."""
        names = []
        for path, _model in self._desk_order_paths():
            for order in picking.sudo().mapped(path):
                names.append(order.display_name)
        return ', '.join(dict.fromkeys(names)) or picking.origin or ''

    @api.model
    def desk_orders(self, picking_type_id, search=''):
        """The open transfers of an operation, to take the goods of an order on its own transfer."""
        domain = self._desk_order_domain() + [('picking_type_id', '=', picking_type_id)]
        if search:
            domain = expression.AND([domain, expression.OR([
                self._desk_order_ref_domain('ilike', search), [('name', 'ilike', search)],
                [('partner_id', 'ilike', search)], [('product_id', 'ilike', search)],
            ])])
        pickings = self.env['stock.picking'].search(domain, order='priority desc, scheduled_date, id', limit=50)
        rows = self._picking_list_data(pickings)
        for row, picking in zip(rows, pickings, strict=True):
            row.update(
                origin=self._desk_order_ref(picking),
                started=self._desk_is_started(picking),
                date=fields.Datetime.to_string(fields.Datetime.context_timestamp(self, picking.scheduled_date))
                if picking.scheduled_date else '')
        return rows

    @api.model
    def _desk_order(self, picking_id):
        """The open receipt or delivery the desk works on, refused when somebody started it."""
        picking = self._get_picking(picking_id)
        if picking.picking_type_code not in ('incoming', 'outgoing') or picking.state not in (
                'confirmed', 'waiting', 'assigned'):
            raise UserError(self.env._("%s is not open anymore.", picking.name))
        if self._desk_is_started(picking):
            raise UserError(self.env._("Somebody started it: finish it in its own screen."))
        return picking

    @api.model
    def _desk_expected(self, picking):
        """What the transfer still expects of each product, in the unit of the product."""
        expected = {}
        for move in picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel')):
            product = move.product_id
            expected[product] = expected.get(product, 0.0) + move.product_uom._compute_quantity(
                move.product_uom_qty, product.uom_id)
        return expected

    @api.model
    def desk_order(self, picking_id):
        """The transfer of an order for the cart: where, who, and what it expects."""
        try:
            picking = self._desk_order(picking_id)
        except UserError as error:
            return self._feedback('error', str(error.args[0]))
        expected = self._desk_expected(picking)
        products = self.env['product.product'].concat(*expected)
        rows = self._desk_product_rows(products, picking.location_id.id)
        return {
            'id': picking.id,
            'name': picking.name,
            'origin': self._desk_order_ref(picking),
            'picking_type_id': picking.picking_type_id.id,
            'partner': {'id': picking.partner_id.id, 'name': picking.partner_id.display_name}
            if picking.partner_id else False,
            'date': fields.Datetime.to_string(fields.Datetime.context_timestamp(self, picking.scheduled_date))
            if picking.scheduled_date else '',
            'source': self._desk_location(picking.location_id),
            'dest': self._desk_location(picking.location_dest_id),
            'lines': [{'product': row, 'expected': self._qty(expected[product], product.uom_id)}
                      for row, product in zip(rows, products, strict=True)],
        }

    @api.model
    def _desk_order_prepare(self, picking, vals, extra):
        """The checked values of the goods of an order. The lines of the products to move give back what they
        hold, so that the stock check counts it."""
        data = self._desk_prepare(dict(
            vals, picking_type_id=picking.picking_type_id.id, location_id=picking.location_id.id,
            location_dest_id=picking.location_dest_id.id))
        data.update(source=picking.location_id, dest=picking.location_dest_id)
        expected = self._desk_expected(picking)
        asked = {}
        for line in data['lines']:
            asked[line['product']] = asked.get(line['product'], 0.0) + line['qty']
        more = [(product, qty) for product, qty in asked.items()
                if self._uom_compare(product.uom_id, qty, expected.get(product, 0.0)) > 0]
        if more and extra != 'add':
            raise DeskAnswer({'extra': [{
                'product': product.display_name,
                'uom': product.uom_id.name,
                'expected': self._qty(expected.get(product, 0.0), product.uom_id),
                'asked': qty,
            } for product, qty in more]})
        picking.move_ids.filtered(lambda move: move.product_id in asked)._do_unreserve()
        return data

    @api.model
    def _desk_order_fill(self, picking, data, force=False):
        """The quantities on the lines of the transfer itself: a product it does not expect gets a move of its
        own, as when a line is added in Inventory."""
        lines = {}
        for line in data['lines']:
            lines.setdefault(line['product'], []).append(line)
        for product, rows in lines.items():
            moves = picking.move_ids.filtered(
                lambda move, product=product: move.product_id == product and move.state not in ('done', 'cancel'))
            if not moves:
                moves = self.env['stock.move'].create({
                    'name': product.display_name,
                    'picking_id': picking.id,
                    'product_id': product.id,
                    'product_uom_qty': sum(row['qty'] for row in rows),
                    'product_uom': product.uom_id.id,
                    'location_id': picking.location_id.id,
                    'location_dest_id': picking.location_dest_id.id,
                })
                moves._action_confirm()
                moves._do_unreserve()
            filled = self.env['stock.move']
            for move, row in self._desk_order_pieces(moves, rows):
                if row['lot_name']:
                    self._desk_lot_lines(move, row)
                else:
                    self._desk_order_take(move, row['qty'], force)
                filled |= move
            filled.picked = True
        return picking

    @api.model
    def _desk_order_pieces(self, moves, rows):
        """[(move, row)]: each move takes what it expects, the last one the rest."""
        product = moves.product_id[:1]
        room = {move: move.product_uom._compute_quantity(move.product_uom_qty, product.uom_id) for move in moves}
        pieces = []
        for row in rows:
            left = row['qty']
            for move in moves:
                taken = left if move == moves[-1] else min(left, max(room[move], 0.0))
                if self._uom_compare(product.uom_id, taken, 0) > 0:
                    pieces.append((move, dict(row, qty=taken)))
                    room[move] -= taken
                    left -= taken
                if self._uom_compare(product.uom_id, left, 0) <= 0:
                    break
        return pieces

    @api.model
    def _desk_order_take(self, move, qty, force):
        """A quantity without a chosen lot: from the free stock as Inventory reserves it, the rest as typed."""
        product = move.product_id
        if not move._should_bypass_reservation():
            qty -= move._update_reserved_quantity(qty, move.location_id, strict=False)
            if self._uom_compare(product.uom_id, qty, 0) > 0 and not force:
                raise UserError(self.env._(
                    "The stock of %s changed in the meantime: check the quantities and try again.",
                    product.display_name))
        if self._uom_compare(product.uom_id, qty, 0) > 0:
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': move.picking_id.id,
                'product_id': product.id,
                'product_uom_id': product.uom_id.id,
                'quantity': qty,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
            })._apply_putaway_strategy()

    @api.model
    def _desk_order_validate(self, picking, backorder):
        """Validate the transfer of an order. Less than expected: the choice of Inventory, a backorder or not,
        asked on the desk first, then made with the window of Inventory."""
        picking = picking.with_context(om_negative_dialog=True)
        action = picking.button_validate()
        if not isinstance(action, dict) or action.get('res_model') != 'stock.backorder.confirmation':
            return action
        if backorder == 'ask':
            raise DeskAnswer({'backorder': [{
                'product': move.product_id.display_name,
                'uom': move.product_uom.name,
                'expected': self._qty(move.product_uom_qty, move.product_uom),
                'done': self._qty(self._desk_picked(move), move.product_uom),
            } for move in picking.move_ids if move.state not in ('done', 'cancel')
                and self._uom_compare(move.product_uom, self._desk_picked(move), move.product_uom_qty) < 0]})
        wizard = self.env['stock.backorder.confirmation'].with_context(**action['context']).create({})
        return wizard.process() if backorder == 'yes' else wizard.process_cancel_backorder()

    @api.model
    def _desk_picked(self, move):
        return move._get_picked_quantity() if move.picked else 0.0

    # ------------------------------------------------------------------
    # Ready transfers
    # ------------------------------------------------------------------

    @api.model
    def desk_ready(self, picking_type_id=False, search=''):
        domain = [('state', '=', 'assigned'), ('company_id', 'in', self.env.companies.ids),
                  ('picking_type_id.code', 'in', ('internal', 'incoming', 'outgoing'))]
        if picking_type_id:
            domain.append(('picking_type_id', '=', picking_type_id))
        if search:
            domain = expression.AND([domain, expression.OR([
                [('name', 'ilike', search)], self._desk_order_ref_domain('ilike', search),
                [('partner_id', 'ilike', search)], [('product_id', 'ilike', search)],
            ])])
        pickings = self.env['stock.picking'].search(domain, order='priority desc, scheduled_date, id', limit=200)
        rows = self._picking_list_data(pickings)
        for row, picking in zip(rows, pickings, strict=True):
            row.update(
                origin=self._desk_order_ref(picking),
                started=self._desk_is_started(picking),
                short=self._desk_is_short(picking),
                date=fields.Datetime.to_string(fields.Datetime.context_timestamp(self, picking.scheduled_date))
                if picking.scheduled_date else '')
        return rows

    @api.model
    def _desk_is_started(self, picking):
        return any(line.om_barcode_qty or line.picked for line in picking.move_line_ids)

    @api.model
    def _desk_is_short(self, picking):
        return any(self._uom_compare(move.product_uom, move.quantity, move.product_uom_qty) < 0
                   for move in picking.move_ids if move.state not in ('done', 'cancel'))

    @api.model
    def desk_validate(self, picking_id):
        """Validate one ready transfer as it is planned. The screen calls it for each selected transfer: each one is
        saved on its own, one that fails does not stop the others."""
        try:
            picking = self._get_picking(picking_id)
        except UserError as error:
            return {'result': 'error', 'message': str(error.args[0])}

        def answer(result, message, **extra):
            return {'id': picking.id, 'name': picking.name, 'result': result, 'message': message, **extra}

        if picking.state == 'done':
            return answer('error', self.env._("Already done."))
        if picking.state != 'assigned':
            return answer('error', self.env._("Not ready."))
        if self._desk_is_started(picking):
            return answer('attention', self.env._("Somebody started it: finish it in its own screen."))
        if self._desk_is_short(picking):
            return answer('attention', self.env._("Not all of it is reserved: open it to decide about the rest."))
        action = None
        try:
            with self.env.cr.savepoint():
                action = picking.with_context(om_negative_dialog=True).button_validate()
                if picking.state != 'done':
                    raise DeskQuestion(self.env._("Inventory asks a question: open the transfer to answer it."))
        except DeskQuestion as question:
            return answer('attention', question.args[0])
        except UserError as error:
            return answer('error', str(error.args[0]))
        return answer('done', self.env._("Done."), action=action if isinstance(action, dict) else False)

    # ------------------------------------------------------------------
    # Today
    # ------------------------------------------------------------------

    @api.model
    def desk_today(self, mine=False):
        """Transfers done and stock lines adjusted since midnight, in the time zone of the user."""
        tz = pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')
        midnight = tz.localize(datetime.combine(
            fields.Date.context_today(self), time.min)).astimezone(UTC).replace(tzinfo=None)
        companies = [('company_id', 'in', self.env.companies.ids)]
        domain = companies + [('state', '=', 'done'), ('date_done', '>=', midnight)]
        counts = companies + [('state', '=', 'done'), ('is_inventory', '=', True), ('date', '>=', midnight),
                              ('quantity', '>', 0)]
        if mine:
            # The responsible is often who made the transfer: who validated it is the last one who changed it.
            domain = expression.AND([domain, ['|', ('user_id', '=', self.env.uid), ('write_uid', '=', self.env.uid)]])
            counts.append(('create_uid', '=', self.env.uid))
        Picking = self.env['stock.picking']
        pickings = Picking.search(domain, order='date_done desc, id desc', limit=200)
        moves = self.env['stock.move'].search(counts, order='date desc, id desc', limit=100)
        return {
            'totals': [{'code': code, 'count': count} for code, count in self._desk_totals(domain).items()],
            'pickings': [{
                'id': picking.id,
                'name': picking.name,
                'code': picking.picking_type_code,
                'type': picking.picking_type_id.name,
                'partner': picking.partner_id.display_name or '',
                'date': fields.Datetime.to_string(fields.Datetime.context_timestamp(self, picking.date_done)),
                'user': picking.write_uid.name,
                'lines': [{
                    'product': move.product_id.display_name,
                    'quantity': self._qty(move.quantity, move.product_uom),
                    'uom': move.product_uom.name,
                } for move in picking.move_ids[:4]],
                'more': max(len(picking.move_ids) - 4, 0),
            } for picking in pickings],
            'counts': [{
                'id': move.id,
                'product': move.product_id.display_name,
                'reference': move.reference or '',
                'location': (move.location_dest_id if move.location_dest_id.usage in ('internal', 'transit')
                             else move.location_id).complete_name,
                'quantity': self._qty(
                    move.quantity if move.location_dest_id.usage in ('internal', 'transit') else -move.quantity,
                    move.product_uom),
                'uom': move.product_uom.name,
                'date': fields.Datetime.to_string(fields.Datetime.context_timestamp(self, move.date)),
                'user': move.create_uid.name,
            } for move in moves],
        }

    @api.model
    def _desk_totals(self, domain):
        totals = {}
        for picking_type, count in self.env['stock.picking']._read_group(domain, ['picking_type_id'], ['__count']):
            totals[picking_type.code] = totals.get(picking_type.code, 0) + count
        return totals
