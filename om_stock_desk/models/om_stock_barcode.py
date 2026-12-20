from datetime import UTC, datetime, time

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL

PAGE = 60


class DeskQuestion(Exception):
    """The validation opened a window: it is undone, the transfer waits for its own screen."""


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
            Domain('code', 'in', ('internal', 'incoming', 'outgoing'))
            & Domain('company_id', 'in', self.env.companies.ids), order='sequence, id')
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
        domain = Domain('usage', 'in', ('internal', 'transit')) & Domain(
            'company_id', 'in', self.env.companies.ids + [False])
        if search:
            domain &= Domain('complete_name', 'ilike', search) | Domain('barcode', '=', search)
        locations = self.env['stock.location'].search(domain, order='complete_name', limit=30)
        return [self._desk_location(location) for location in locations]

    @api.model
    def desk_partners(self, search=''):
        partners = self.env['res.partner'].search(
            Domain('display_name', 'ilike', search or '') & self._company_domain(), limit=20)
        return [{'id': partner.id, 'name': partner.display_name} for partner in partners]

    @api.model
    def _desk_stock_domain(self, location_id):
        domain = Domain('location_id.usage', 'in', ('internal', 'transit')) & Domain(
            'company_id', 'in', self.env.companies.ids)
        return domain & Domain('location_id', 'child_of', location_id) if location_id else domain

    @api.model
    def _desk_figures(self, products, location_id):
        """On hand, reserved and free of each product in a location, in one query."""
        groups = self.env['stock.quant']._read_group(
            self._desk_stock_domain(location_id) & Domain('product_id', 'in', products.ids),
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
        domain = Domain('type', '=', 'consu') & self._company_domain()
        if search:
            domain &= (Domain('name', 'ilike', search) | Domain('default_code', 'ilike', search)
                       | Domain('barcode', 'ilike', search))
        if category_id:
            domain &= Domain('categ_id', 'child_of', category_id)
        if in_stock:
            stock = self.env['stock.quant']._search(
                self._desk_stock_domain(location_id) & Domain('quantity', '>', 0))
            domain &= Domain('id', 'in', stock.subselect(stock.table.product_id))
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
        quants = self._internal_quants(Domain('product_id', '=', product.id))
        holders = self.env['stock.move.line'].search(
            Domain('product_id', '=', product.id) & Domain('state', 'in', ('assigned', 'partially_available'))
            & Domain('quantity', '>', 0) & Domain('picking_id', '!=', False)
            & Domain('location_id.usage', 'in', ('internal', 'transit')), order='date, id', limit=50)
        return {
            **self._desk_product_rows(product, False)[0],
            'quants': [dict(row, free=self._qty(quant.quantity - quant.reserved_quantity, quant.uom_id))
                       for row, quant in zip(self._quant_rows(quants), quants, strict=True)],
            'holders': [{
                'id': line.picking_id.id,
                'name': line.picking_id.name,
                'partner': line.picking_id.partner_id.display_name or '',
                'location': line.location_id.complete_name,
                'lot': line.lot_id.name or '',
                'quantity': self._qty(line.quantity, line.uom_id),
                'uom': line.uom_id.name,
            } for line in holders],
        }

    @api.model
    def desk_lots(self, product_id, location_id=False):
        """Lots of a product with free stock in a location, the first to expire or to come in first."""
        groups = self.env['stock.quant']._read_group(
            self._desk_stock_domain(location_id) & Domain('product_id', '=', product_id)
            & Domain('lot_id', '!=', False),
            ['lot_id'], ['quantity:sum', 'reserved_quantity:sum'])
        rows = []
        for lot, quantity, reserved in groups:
            uom = lot.product_id.uom_id
            if uom.compare(quantity, reserved) > 0:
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
            return {'kind': 'picking', 'name': res['picking'].name}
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
        return self._feedback('error', self.env._("Unknown barcode: %s", barcode))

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
            qty = product.uom_id.round(float(row.get('qty') or 0)) if product else 0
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
                lot = lot.search(Domain('name', '=', lot_name) & Domain('product_id', '=', product.id) & Domain(
                    'company_id', 'in', [picking_type.company_id.id, False]), limit=1)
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
        domain = self._desk_stock_domain(data['source'].id) & Domain('product_id', 'in', products.ids)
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
            if product.uom_id.compare(line['qty'], free) > 0:
                missing.append({'line': line, 'on_hand': on_hand, 'free': free})
        return missing

    @api.model
    def desk_transfer(self, vals, shortage='ask'):
        """Make a transfer and validate it. ``shortage``: 'ask' sends back what is missing and does nothing,
        'available' moves what is free, 'all' moves everything, as a user who types the quantities in Inventory."""
        try:
            with self.env.cr.savepoint():
                data = self._desk_prepare(vals)
                missing = self._desk_missing(data)
                if missing and shortage == 'ask':
                    return {'missing': [{
                        'product': row['line']['product'].display_name,
                        'lot': row['line']['lot_name'],
                        'uom': row['line']['product'].uom_id.name,
                        'asked': row['line']['qty'],
                        'on_hand': self._qty(row['on_hand'], row['line']['product'].uom_id),
                        'free': self._qty(row['free'], row['line']['product'].uom_id),
                    } for row in missing]}
                if missing and shortage == 'available':
                    for row in missing:
                        row['line']['qty'] = row['line']['product'].uom_id.round(
                            row['free'], rounding_method='DOWN')
                    data['lines'] = [line for line in data['lines'] if line['qty'] > 0]
                    if not data['lines']:
                        raise UserError(self.env._("Nothing is free in %s.", data['source'].complete_name))
                picking = self._desk_create(data, force=shortage == 'all')
                # om_negative_dialog: with the negative stock app, its dialog instead of a refusal
                action = picking.with_context(om_negative_dialog=True).button_validate()
        except UserError as error:
            return self._feedback('error', str(error.args[0]))
        result = self.desk_result(picking.id)
        if isinstance(action, dict):
            result['action'] = action
        return result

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
                'product_id': product.id,
                'product_uom_qty': qty,
                'uom_id': product.uom_id.id,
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
            if move.uom_id.compare(move.quantity, move.product_uom_qty) < 0:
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
            'uom_id': product.uom_id.id,
            'lot_id': line['lot'].id,
            'lot_name': False if line['lot'] else line['lot_name'],
            'location_dest_id': move.location_dest_id.id,
        }
        rows = []
        if move.location_id.usage in ('internal', 'transit') and product.is_storable:
            quants = self.env['stock.quant'].search(
                self._desk_stock_domain(move.location_id.id) & Domain('lot_id', '=', line['lot'].id))
            for quant in quants:
                taken = min(quant.quantity - quant.reserved_quantity, left)
                if product.uom_id.compare(taken, 0) > 0:
                    rows.append(dict(vals, quantity=taken, location_id=quant.location_id.id,
                                     package_id=quant.package_id.id, owner_id=quant.owner_id.id))
                    left -= taken
        if product.uom_id.compare(left, 0) > 0:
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
        return self._feedback('success', self.env._("%s is done.", picking.name),
                              picking_id=picking.id, name=picking.name, done=True, sound='done')

    # ------------------------------------------------------------------
    # Ready transfers
    # ------------------------------------------------------------------

    @api.model
    def desk_ready(self, picking_type_id=False, search=''):
        domain = (Domain('state', '=', 'assigned') & Domain('company_id', 'in', self.env.companies.ids)
                  & Domain('picking_type_id.code', 'in', ('internal', 'incoming', 'outgoing')))
        if picking_type_id:
            domain &= Domain('picking_type_id', '=', picking_type_id)
        if search:
            domain &= (Domain('name', 'ilike', search) | Domain('origin', 'ilike', search)
                       | Domain('partner_id', 'ilike', search) | Domain('product_id', 'ilike', search))
        pickings = self.env['stock.picking'].search(domain, order='priority desc, scheduled_date, id', limit=200)
        rows = self._picking_list_data(pickings)
        for row, picking in zip(rows, pickings, strict=True):
            row.update(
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
        return any(move.uom_id.compare(move.quantity, move.product_uom_qty) < 0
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
        midnight = datetime.combine(
            fields.Date.context_today(self), time.min, tzinfo=self.env.tz).astimezone(UTC).replace(tzinfo=None)
        companies = Domain('company_id', 'in', self.env.companies.ids)
        domain = companies & Domain('state', '=', 'done') & Domain('date_done', '>=', midnight)
        counts = companies & Domain('state', '=', 'done') & Domain('is_inventory', '=', True) & Domain(
            'date', '>=', midnight) & Domain('quantity', '>', 0)
        if mine:
            # The responsible is often who made the transfer: who validated it is the last one who changed it.
            domain &= Domain('user_id', '=', self.env.uid) | Domain('write_uid', '=', self.env.uid)
            counts &= Domain('create_uid', '=', self.env.uid)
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
                    'quantity': self._qty(move.quantity, move.uom_id),
                    'uom': move.uom_id.name,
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
                    move.uom_id),
                'uom': move.uom_id.name,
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
