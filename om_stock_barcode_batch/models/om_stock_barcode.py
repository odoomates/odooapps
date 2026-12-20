from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class OmStockBarcode(models.AbstractModel):
    """Batch, wave and cluster picking: the orders of a batch in one walk. A scan finds the order itself, then goes
    through the same methods as a single transfer."""

    _inherit = 'om.stock.barcode'

    # ------------------------------------------------------------------
    # Open a batch
    # ------------------------------------------------------------------

    @api.model
    def _batch_enabled(self):
        return self.env['stock.picking.batch'].has_access('read')

    @api.model
    def _open_batch_domain(self):
        return (Domain('state', 'in', ('draft', 'in_progress')) & Domain('company_id', 'in', self.env.companies.ids)
                & Domain('picking_ids', '!=', False)
                & Domain('picking_type_id.code', 'in', ('incoming', 'outgoing', 'internal')))

    @api.model
    def get_home(self):
        home = super().get_home()
        if self._batch_enabled():
            home['batches'] = self.env['stock.picking.batch'].search_count(self._open_batch_domain())
        return home

    @api.model
    def _resolve(self, barcode, products=None):
        res = super()._resolve(barcode, products=products)
        if len(res) == 1 and res['barcode'] and self._batch_enabled():
            batch = self.env['stock.picking.batch'].search(
                Domain('name', '=', res['barcode']) & Domain('company_id', 'in', self.env.companies.ids), limit=1)
            if batch:
                res['batch'] = batch
        return res

    @api.model
    def home_scan(self, barcode):
        batch = self._resolve(barcode).get('batch')
        if not batch:
            return super().home_scan(barcode)
        if batch.state in ('done', 'cancel'):
            return self._feedback('error', self.env._("%s is already done or cancelled.", batch.name))
        return {'open': 'batch', 'id': batch.id}

    @api.model
    def get_batches(self, search=''):
        domain = self._open_batch_domain()
        if search:
            domain &= (Domain('name', 'ilike', search) | Domain('description', 'ilike', search)
                       | Domain('user_id', 'ilike', search) | Domain('picking_ids.name', 'ilike', search)
                       | Domain('picking_ids.origin', 'ilike', search))
        batches = self.env['stock.picking.batch'].search(
            domain, order='scheduled_date, id', limit=80)
        now = fields.Datetime.now()
        rows = [{
            'id': batch.id,
            'name': batch.name,
            'description': batch.description or '',
            'type': batch.picking_type_id.name,
            'user': batch.user_id.name or '',
            'mine': batch.user_id == self.env.user,
            'wave': batch.is_wave,
            'cluster': self._is_cluster(batch),
            'date': fields.Datetime.to_string(batch.scheduled_date) if batch.scheduled_date else '',
            'late': bool(batch.scheduled_date and batch.scheduled_date < now),
            'orders': len(batch.picking_ids),
            'lines': len(batch.move_line_ids),
        } for batch in batches]
        rows.sort(key=lambda row: not row['mine'])
        return {'batches': rows}

    @api.model
    def _get_batch(self, batch_id):
        batch = self.env['stock.picking.batch'].browse(batch_id).exists()
        if not batch:
            raise UserError(self.env._("This batch does not exist anymore."))
        batch.check_access('write')
        batch.picking_ids.check_access('write')
        return batch

    @api.model
    def _is_cluster(self, batch):
        return batch.picking_type_id.om_barcode_cluster and batch.picking_type_id.code != 'incoming'

    @api.model
    def _batch_pickings(self, batch):
        return batch.picking_ids.filtered(lambda picking: picking.state not in ('done', 'cancel')).sorted(
            lambda picking: (picking.batch_sequence, picking.id))

    @api.model
    def _batch_walk(self, batch):
        """The open lines of all the orders, in the order of the walk."""
        names = {}

        def key(line):
            picking = line.picking_id
            location = line.location_dest_id if picking.picking_type_code == 'incoming' else line.location_id
            if location not in names:
                names[location] = location.complete_name or ''
            if line.product_id not in names:
                names[line.product_id] = line.product_id.display_name or ''
            return names[location], names[line.product_id], picking.batch_sequence, picking.id, line.id
        return self._batch_pickings(batch).move_line_ids.sorted(key)

    # ------------------------------------------------------------------
    # Batch data
    # ------------------------------------------------------------------

    @api.model
    def get_batch(self, batch_id):
        batch = self._get_batch(batch_id)
        picking_type = batch.picking_type_id
        pickings = self._batch_pickings(batch)
        number = {picking: index for index, picking in enumerate(pickings, start=1)}
        products, locations = {}, {}

        def product_data(product):
            if product not in products:
                products[product] = self._product_data(product)
            return products[product]

        def location_data(location):
            if location not in locations:
                locations[location] = self._loc(location)
            return locations[location]

        lines = []
        figures = {picking: {'lines': 0, 'complete': 0, 'started': False} for picking in pickings}
        for line in self._batch_walk(batch):
            picking = line.picking_id
            done = self._line_done(line)
            complete = bool(done) and line.product_uom_id.compare(done, line.quantity) >= 0
            figures[picking]['lines'] += 1
            figures[picking]['complete'] += complete
            figures[picking]['started'] |= bool(done)
            lines.append({
                'id': line.id,
                'order': picking.id,
                'number': number[picking],
                'product': product_data(line.product_id),
                # an order that was not reserved completely goes beyond its line
                'demand': self._qty(max(line.quantity, done), line.product_uom_id),
                'done': self._qty(done, line.product_uom_id),
                'uom': line.product_uom_id.name,
                'lot': line.lot_id.name or line.lot_name or '',
                'package': line.package_id.name or '',
                'result_package': line.result_package_id.name or '',
                'location_dest': location_data(line.location_dest_id),
                'dest_scanned': line.om_barcode_dest_scanned,
                'group': location_data(self._group_location(picking, line)),
                'complete': complete,
            })
        missing = []
        for picking in pickings:
            for move, left in self._batch_unreserved(picking):
                figures[picking]['lines'] += 1
                missing.append({
                    'move_id': move.id,
                    'order': picking.id,
                    'number': number[picking],
                    'product': product_data(move.product_id),
                    'demand': self._qty(left, move.product_uom),
                    'uom': move.product_uom.name,
                })
        return {
            'id': batch.id,
            'name': batch.name,
            'state': batch.state,
            'user': batch.user_id.name or '',
            'code': picking_type.code,
            'type': picking_type.name,
            'cluster': self._is_cluster(batch),
            'orders': [{
                'id': picking.id,
                'number': number[picking],
                'name': picking.name,
                'partner': picking.partner_id.display_name or '',
                'origin': picking.origin or '',
                'box': picking.om_barcode_box_id.name or '',
                'lines': figures[picking]['lines'],
                'complete': figures[picking]['complete'],
                'started': figures[picking]['started'],
                'ready': bool(figures[picking]['lines']) and figures[picking]['complete'] == figures[picking]['lines'],
            } for picking in pickings],
            'lines': lines,
            'missing': missing,
            'progress': {
                'done': sum(1 for line in lines if line['complete']),
                'total': len(lines) + len(missing),
            },
            'pending_dest': len(self._batch_pending_dest(batch)),
            'rules': {
                'source': picking_type.om_barcode_require_source,
                'dest': picking_type.om_barcode_require_dest,
                'lots': picking_type.use_create_lots or picking_type.use_existing_lots,
            },
            'source_internal': picking_type.code != 'incoming',
            'dest_internal': picking_type.code != 'outgoing',
            'settings': self._settings(),
        }

    @api.model
    def _batch_unreserved(self, picking):
        """The part of each move that is neither on a line nor scanned: [(move, quantity in its unit)]. A line can be
        scanned beyond its reserved quantity when the order was not reserved completely."""
        result = []
        for move in picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel')):
            covered = sum(ml.product_uom_id._compute_quantity(max(ml.quantity, self._line_done(ml)), move.product_uom)
                          for ml in move.move_line_ids)
            left = move.product_uom_qty - covered
            if move.product_uom.compare(left, 0) > 0:
                result.append((move, left))
        return result

    @api.model
    def _batch_pending_dest(self, batch):
        return self._batch_pickings(batch).move_line_ids.filtered(
            lambda ml: ml.om_barcode_qty > 0 and not ml.om_barcode_dest_scanned)

    @api.model
    def _batch_answer(self, batch, feedback, state, **extra):
        feedback.update(state=state, batch=self.get_batch(batch.id), **extra)
        return feedback

    # ------------------------------------------------------------------
    # Scans
    # ------------------------------------------------------------------

    @api.model
    def batch_scan(self, batch_id, barcode, state=None):
        batch = self._get_batch(batch_id)
        state = dict(state or {})
        if batch.state in ('done', 'cancel'):
            return self._batch_answer(
                batch, self._feedback('error', self.env._("This batch is already done.")), state)
        try:
            with self.env.cr.savepoint():
                if batch.state == 'draft':
                    batch.action_confirm()
                feedback = self._batch_scan(batch, barcode, state)
        except UserError as error:
            feedback = self._feedback('error', str(error.args[0]) if error.args else str(error))
        return self._batch_answer(batch, feedback, state)

    @api.model
    def _batch_scan(self, batch, barcode, state):
        products = batch.picking_ids.move_ids.product_id
        res = self._resolve(barcode, products=products)
        if res.get('picking') and res['picking'] in batch.picking_ids:
            return self._feedback('info', self.env._("%s is in this batch.", res['picking'].name))
        if res.get('batch') or res.get('picking') or res.get('picking_type'):
            if res.get('batch') == batch:
                return self._feedback('info', self.env._("You are in %s.", batch.name))
            return self.home_scan(barcode)
        pending_product = self.env['product.product'].browse(state.get('pending_product_id') or []).exists()
        if state.get('pending_box') and not res.get('product'):
            return self._batch_scan_box(batch, res, state)
        if res.get('location') and not res.get('product'):
            return self._batch_scan_location(batch, res['location'], state)
        if res.get('package') and not res.get('product'):
            return self._batch_scan_package(batch, res['package'], state)
        if res.get('location'):
            feedback = self._batch_scan_location(batch, res['location'], state)
            if feedback['type'] == 'error':
                return feedback
        if res.get('product'):
            return self._batch_scan_product(batch, res['product'], res.get('qty') or 1.0, state,
                                            lot_name=res.get('lot_name'), expiry=res.get('expiry'))
        if res.get('unknown_gtin'):
            return self._feedback('error', self.env._("No product has the barcode %s.", res['unknown_gtin']))
        if pending_product:
            return self._batch_scan_product(batch, pending_product, state.get('pending_qty') or 1.0, state,
                                            lot_name=res.get('lot_name') or barcode, expiry=res.get('expiry'))
        if res.get('lots'):
            product = res['lots'].product_id & products or res['lots'].product_id
            if len(product) > 1:
                return self._feedback('warning', self.env._(
                    "Several products have the lot %s: scan the product first.", res['lot_name']))
            return self._batch_scan_product(batch, product, 1.0, state, lot_name=res['lot_name'])
        return self._feedback('error', self.env._("Unknown barcode: %s", barcode))

    @api.model
    def _batch_scan_location(self, batch, location, state):
        pickings = self._batch_pickings(batch)
        rules = batch.picking_type_id

        def inside(parents):
            return any(parent.usage in ('internal', 'transit') and location._child_of(parent) for parent in parents)

        in_source, in_dest = inside(pickings.location_id), inside(pickings.location_dest_id)
        pending = self._batch_pending_dest(batch)
        has_lines = any(ml.location_id._child_of(location) for ml in pickings.move_line_ids)
        if in_dest and pending and (not in_source or rules.om_barcode_require_dest or not has_lines):
            if location.usage == 'view':
                return self._feedback('error', self.env._(
                    "%s is a view location: scan a location where products can be stored.", location.complete_name))
            for line in pending:
                self._split_scanned(line)
            pending.write({'location_dest_id': location.id, 'om_barcode_dest_scanned': True})
            return self._feedback('success', self.env._(
                "%(count)s line(s) put in %(location)s.", count=len(pending), location=location.complete_name))
        if in_source:
            if rules.om_barcode_require_dest and pending and inside(pickings.location_dest_id):
                return self._feedback('error', self.env._("Scan the destination of the scanned products first."))
            state['source_location_id'] = location.id
            state['source_location_name'] = location.complete_name
            for key in ('pending_product_id', 'pending_product_name', 'pending_qty'):
                state.pop(key, None)
            return self._feedback(
                'success', self.env._("Picking from %s.", location.complete_name), sound='location')
        if in_dest:
            return self._feedback('warning', self.env._(
                "Scan the products to put in %s first.", location.complete_name))
        return self._feedback('error', self.env._(
            "%s is not a location of this batch.", location.complete_name))

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------

    @api.model
    def _batch_candidates(self, batch, product, source, lot, lot_name):
        """Where the next unit of the product goes: [(picking, line or empty, quantity left in the product unit)],
        the best first: the scanned place, the scanned lot, then the order of the walk. What has no line yet comes
        last."""
        rows = []
        for index, line in enumerate(self._batch_walk(batch)):
            if line.product_id != product or not self._is_open(line):
                continue
            left = line.quantity - self._line_done(line)
            if line.product_uom_id.compare(left, 0) <= 0:
                continue
            same_place = not source or line.location_id._child_of(source)
            same_lot = not lot_name or (lot and line.lot_id == lot) or (not line.lot_id and line.lot_name == lot_name)
            rows.append((
                (not (same_place and same_lot), not same_lot, bool(line.lot_id), index),
                (line.picking_id, line, line.product_uom_id._compute_quantity(left, product.uom_id, round=False),
                 same_place and same_lot)))
        rows.sort(key=lambda row: row[0])
        candidates = [row[1] for row in rows]
        for picking in self._batch_pickings(batch):
            for move, left in self._batch_unreserved(picking):
                if move.product_id == product:
                    candidates.append((
                        picking, self.env['stock.move.line'],
                        move.product_uom._compute_quantity(left, product.uom_id, round=False), False))
        return candidates

    @api.model
    def _batch_lot(self, batch, product, lot_name):
        return self.env['stock.lot'].search(
            Domain('name', '=', lot_name) & Domain('product_id', '=', product.id)
            & Domain('company_id', 'in', [batch.company_id.id, False]), limit=1)

    @api.model
    def _batch_scan_product(self, batch, product, qty, state, lot_name=None, expiry=None):
        picking_type = batch.picking_type_id
        source = self._source_location(state)
        if product not in batch.picking_ids.move_ids.product_id:
            return self._feedback('error', self.env._("%s is not in this batch.", product.display_name))
        if picking_type.om_barcode_require_source and picking_type.code != 'incoming' and not source \
                and self.env.user.has_group('stock.group_stock_multi_locations'):
            return self._feedback('warning', self.env._("Scan the source location first."))
        tracked = product.tracking in ('lot', 'serial') and (
            picking_type.use_create_lots or picking_type.use_existing_lots)
        lot_name = self._clean_lot_name(lot_name) if tracked else ''
        pending = state.get('pending_box')
        if pending and (pending['product_id'] != product.id or (tracked and lot_name != pending['lot_name'])
                        or product.tracking == 'serial'):
            return self._feedback('warning', self.env._(
                "Scan the box of %s first.", pending['product_name']), sound='ask')
        if tracked and not lot_name:
            state.update(pending_product_id=product.id, pending_product_name=product.display_name, pending_qty=qty)
            if product.tracking == 'serial':
                message = self.env._("Scan the serial number of %s.", product.display_name)
            else:
                message = self.env._("Scan the lot number of %s.", product.display_name)
            return self._feedback('warning', message, sound='ask')
        for key in ('pending_product_id', 'pending_product_name', 'pending_qty'):
            state.pop(key, None)
        lot = self._batch_lot(batch, product, lot_name) if tracked else self.env['stock.lot']
        if product.tracking == 'serial' and tracked:
            used = self._batch_pickings(batch).move_line_ids.filtered(
                lambda ml: ml.product_id == product and lot_name in (ml.lot_id.name, ml.lot_name)
                and self._line_done(ml) > 0)
            if used:
                return self._feedback('error', self.env._(
                    "Serial number %(lot)s is already scanned for %(order)s.",
                    lot=lot_name, order=used[:1].picking_id.name))
        if not source and lot and picking_type.code != 'incoming':
            # The lot tells the place when it is in one place only.
            places = self.env['stock.quant'].search(
                Domain('lot_id', '=', lot.id) & Domain('quantity', '>', 0)
                & Domain('location_id', 'child_of', batch.picking_ids.location_id.ids)).location_id
            source = places if len(places) == 1 else source
        if self._is_cluster(batch):
            return self._batch_ask_box(batch, product, qty, state, source, lot, lot_name, expiry)
        left, last = qty, False
        while product.uom_id.compare(left, 0) > 0:
            candidates = self._batch_candidates(batch, product, source, lot, lot_name)
            if not candidates:
                raise UserError(self._batch_enough_message(product, qty, qty - left))
            picking, line, room, exact = candidates[0]
            taken = min(room, left)
            last = self._batch_take(picking, line, exact, product, taken, source, lot_name, expiry)
            left -= taken
        state['last_line_id'] = last.id
        return self._feedback('success', self.env._(
            "%(product)s: %(done)s / %(demand)s for %(order)s", product=product.display_name,
            done=self._fmt(last.om_barcode_qty), demand=self._fmt(max(last.quantity, last.om_barcode_qty)),
            order=last.picking_id.name),
            line_id=last.id, order_id=last.picking_id.id)

    @api.model
    def _batch_enough_message(self, product, qty, room):
        if product.uom_id.compare(room, 0) > 0:
            return self.env._("Only %(left)s of %(product)s left to pick in this batch, not %(qty)s.",
                              left=self._fmt(room), product=product.display_name, qty=self._fmt(qty))
        return self.env._("All the %s of this batch is already picked.", product.display_name)

    @api.model
    def _batch_take(self, picking, line, exact, product, qty, source, lot_name, expiry):
        """Register the quantity for one order. Returns its line."""
        if line and exact:
            return self._add(line, product.uom_id._compute_quantity(qty, line.product_uom_id))
        state = {'source_location_id': source.id}
        feedback = self._scan_product(picking, product, qty, state, lot_name=lot_name or None, expiry=expiry)
        if feedback['type'] != 'success':
            raise UserError(feedback['message'])
        return self.env['stock.move.line'].browse(feedback['line_id'])

    # ------------------------------------------------------------------
    # Cluster: a box per order
    # ------------------------------------------------------------------

    @api.model
    def _batch_ask_box(self, batch, product, qty, state, source, lot, lot_name, expiry):
        """Cluster picking registers nothing before the box: the scan chooses the order and asks for its box."""
        pending = state.get('pending_box')
        if pending:
            qty += pending['qty']
        candidates = self._batch_candidates(batch, product, source, lot, lot_name)
        if pending:
            candidates = [row for row in candidates
                          if row[0].id == pending['order_id'] and row[1].id == pending['line_id']]
        if not candidates:
            state.pop('pending_box', None)
            raise UserError(self._batch_enough_message(product, qty, 0))
        picking, line, room, exact = candidates[0]
        if not exact and line:
            # Checked now and not with the box: the lot or the place is refused while the product is in the hand.
            self._batch_check_other_stock(picking, product, source, lot, lot_name)
        taken = min(qty, room)
        state['pending_box'] = {
            'order_id': picking.id,
            'order': picking.name,
            'line_id': line.id,
            'product_id': product.id,
            'product_name': product.display_name,
            'qty': taken,
            'uom': product.uom_id.name,
            'lot_name': lot_name,
            'expiry': expiry and str(expiry),
            'box': picking.om_barcode_box_id.name or '',
        }
        if product.uom_id.compare(qty, room) > 0:
            return self._feedback('warning', self.env._(
                "%(order)s needs %(qty)s only: put %(qty)s in its box.", order=picking.name, qty=self._fmt(taken)),
                line_id=line.id, order_id=picking.id, sound='ask')
        return self._feedback('success', self._batch_box_prompt(picking, taken),
                              line_id=line.id, order_id=picking.id)

    @api.model
    def _batch_check_other_stock(self, picking, product, source, lot, lot_name):
        if not product.is_storable or picking.location_id.usage not in ('internal', 'transit'):
            return
        place = source or picking.location_id
        if lot_name and not lot:
            raise UserError(self.env._("Lot or serial number %(lot)s does not exist for %(product)s.",
                                       lot=lot_name, product=product.display_name))
        if self._quant_qty(product, place, lot or None) <= 0:
            raise UserError(self.env._("%(product)s is not in %(location)s.", product=lot_name or product.display_name,
                                       location=place.complete_name))

    @api.model
    def _batch_box_prompt(self, picking, qty):
        if picking.om_barcode_box_id:
            return self.env._("Put %(qty)s in box %(box)s (%(order)s) and scan the box.", qty=self._fmt(qty),
                              box=picking.om_barcode_box_id.name, order=picking.name)
        return self.env._("Put %(qty)s in an empty box for %(order)s and scan the box.",
                          qty=self._fmt(qty), order=picking.name)

    @api.model
    def _batch_scan_box(self, batch, res, state):
        pending = state['pending_box']
        picking = self._batch_pickings(batch).filtered(lambda rec: rec.id == pending['order_id'])
        product = self.env['product.product'].browse(pending['product_id'])
        if not picking:
            state.pop('pending_box')
            raise UserError(self.env._("%s is not in this batch anymore.", pending['order']))
        package = res.get('package') or self.env['stock.package']
        if not package:
            name = res.get('new_package_name') or (len(res) == 1 and res['barcode'])
            if not name or picking.om_barcode_box_id:
                return self._feedback('error', self._batch_box_prompt(picking, pending['qty']), sound='error')
            # A write on the batch: of two pickers who scan one new label together, the second finds the box made.
            batch.om_barcode_box_count += 1
            package = package.create({'name': name})
        self._batch_give_box(batch, picking, package)
        source = self._source_location(state)
        lot_name = pending['lot_name']
        lot = self._batch_lot(batch, product, lot_name) if lot_name else self.env['stock.lot']
        # What is left is read again: somebody else may have picked it while the product was in the hand.
        rows = [row for row in self._batch_candidates(batch, product, source, lot, lot_name) if row[0] == picking]
        rows = [row for row in rows if row[1].id == pending['line_id']] or rows
        if not rows or product.uom_id.compare(rows[0][2], pending['qty']) < 0:
            state.pop('pending_box')
            raise UserError(self.env._("%(product)s was picked for %(order)s in the meantime. Put it back.",
                                       product=product.display_name, order=picking.name))
        _picking, line, _room, exact = rows[0]
        line = self._batch_take(
            picking, line, exact, product, pending['qty'], source, lot_name, pending['expiry'])
        if line.result_package_id != package:
            line.write({'result_package_id': package.id, 'is_entire_pack': False})
        state.pop('pending_box')
        state['last_line_id'] = line.id
        return self._feedback('success', self.env._(
            "%(product)s: %(done)s / %(demand)s in box %(box)s", product=product.display_name,
            done=self._fmt(line.om_barcode_qty), demand=self._fmt(max(line.quantity, line.om_barcode_qty)),
            box=package.name),
            line_id=line.id, order_id=picking.id)

    @api.model
    def _batch_give_box(self, batch, picking, package):
        """The box takes the products of this order, and of no other one."""
        box = picking.om_barcode_box_id
        owner = package.om_barcode_picking_id
        if owner and owner != picking and owner.state not in ('done', 'cancel') and (
                owner.om_barcode_box_id == package or package in owner.move_line_ids.result_package_id):
            if box:
                raise UserError(self.env._("Box %(wrong)s is for %(other)s. Put it in box %(box)s for %(order)s.",
                                           wrong=package.name, other=owner.name, box=box.name, order=picking.name))
            raise UserError(self.env._("Box %(wrong)s is for %(other)s. Take another box for %(order)s.",
                                       wrong=package.name, other=owner.name, order=picking.name))
        if box == package:
            return
        if box:
            raise UserError(self.env._("Put it in box %(box)s for %(order)s, not in %(wrong)s.",
                                       box=box.name, order=picking.name, wrong=package.name))
        if any(quant.quantity > 0 for quant in package.contained_quant_ids):
            raise UserError(self.env._("Box %s is not empty.", package.name))
        if self.env['stock.move.line'].search_count(
                Domain('result_package_id', '=', package.id) & Domain('picking_id', '!=', picking.id)
                & Domain('state', 'not in', ('done', 'cancel')), limit=1):
            raise UserError(self.env._("Box %s is used in another transfer.", package.name))
        package.om_barcode_picking_id = picking
        picking.om_barcode_box_id = package

    @api.model
    def _batch_scan_package(self, batch, package, state):
        quants = package.contained_quant_ids.filtered(lambda quant: quant.quantity > 0)
        pickings = self._batch_pickings(batch)
        if not quants:
            if not self._is_cluster(batch):
                return self._feedback('warning', self.env._(
                    "Package %s is empty. To pack one order, open the order.", package.name))
            owner = pickings.filtered(lambda picking: picking.om_barcode_box_id == package)
            picking = owner or pickings.filtered(lambda picking: not picking.om_barcode_box_id)[:1]
            if not picking:
                return self._feedback('warning', self.env._("Every order has its box. Scan a product."))
            if not owner:
                self._batch_give_box(batch, picking, package)
            return self._feedback('success', self.env._(
                "Box %(box)s is for %(order)s.", box=package.name, order=picking.name),
                sound='location', order_id=picking.id)
        source = self._source_location(state)
        if source and not package.location_id._child_of(source):
            return self._feedback('error', self.env._(
                "Package %(package)s is in %(location)s, not in the scanned location.",
                package=package.name, location=package.location_id.complete_name))
        packages = self.env['stock.package'].search([('id', 'child_of', package.id)])
        picking = pickings.move_line_ids.filtered(lambda line: line.package_id in packages).picking_id
        if not picking:
            return self._feedback('error', self.env._("Package %s is not in this batch.", package.name))
        if len(picking) > 1:
            return self._feedback('warning', self.env._(
                "Package %s has products of several orders: scan the products.", package.name))
        reserved = sum(picking.move_line_ids.filtered(lambda line: line.package_id in packages).mapped(
            'quantity_product_uom'))
        if quants[:1].product_uom_id.compare(reserved, sum(quants.mapped('quantity'))) < 0:
            return self._feedback('warning', self.env._(
                "%(order)s needs a part of package %(package)s only: scan the products.",
                order=picking.name, package=package.name))
        return dict(self._take_package(picking, package, state), order_id=picking.id)

    @api.model
    def batch_new_box(self, batch_id, picking_id, state=None):
        """The box of the order is full: the next product goes to another one."""
        batch = self._get_batch(batch_id)
        state = dict(state or {})
        picking = self._batch_pickings(batch).filtered(lambda rec: rec.id == picking_id)
        if not picking:
            return self._batch_answer(batch, self._feedback(
                'error', self.env._("This order is not in the batch anymore.")), state)
        for line in picking.move_line_ids.filtered(
                lambda ml: ml.om_barcode_qty > 0 and ml.result_package_id == picking.om_barcode_box_id):
            # What is in the full box stays on its own line, closed; the rest of the line goes to the next box.
            self._split_scanned(line).result_package_id = False
            line.om_barcode_packed = True
        picking.om_barcode_box_id = False
        if state.get('pending_box', {}).get('order_id') == picking.id:
            state['pending_box'] = dict(state['pending_box'], box='')
        return self._batch_answer(batch, self._feedback(
            'success', self.env._("Scan an empty box for %s with its next product.", picking.name),
            order_id=picking.id, sound='ask'), state)

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------

    @api.model
    def batch_set_qty(self, batch_id, line_id, qty, state=None, seen=None, delta=None):
        """Type the quantity of a line, or add ``delta``. ``seen``: the quantity on the screen of the user; when
        another picker changed the line in the meantime nothing is overwritten."""
        batch = self._get_batch(batch_id)
        state = dict(state or {})

        def set_qty():
            line = self._batch_pickings(batch).move_line_ids.filtered(lambda ml: ml.id == line_id)
            if not line:
                raise UserError(self.env._("This line is not in the batch anymore."))
            product, done = line.product_id, self._line_done(line)
            if seen is not None and line.product_uom_id.compare(done, float(seen)) != 0:
                raise UserError(self.env._(
                    "Somebody else picked %(product)s in the meantime: now %(qty)s. Your quantity is not saved.",
                    product=product.display_name, qty=self._fmt(done)))
            new = max(done + float(delta) if delta is not None else float(qty or 0), 0.0)
            room = max(line.quantity, done) + sum(
                move.product_uom._compute_quantity(left, line.product_uom_id)
                for move, left in self._batch_unreserved(line.picking_id) if move == line.move_id)
            if line.product_uom_id.compare(new, room) > 0:
                raise UserError(self.env._("%(order)s needs %(qty)s only.", order=line.picking_id.name,
                                           qty=self._fmt(room)))
            if new and product.tracking in ('lot', 'serial') and not (line.lot_id or line.lot_name) and (
                    batch.picking_type_id.use_create_lots or batch.picking_type_id.use_existing_lots):
                raise UserError(self.env._("Scan the lot or serial number of %s.", product.display_name))
            if batch.state == 'draft':
                batch.action_confirm()
            if self._is_cluster(batch) and line.product_uom_id.compare(new, done) > 0:
                if state.get('pending_box'):
                    raise UserError(self.env._(
                        "Scan the box of %s first.", state['pending_box']['product_name']))
                return self._batch_ask_line_box(line, new - done, state)
            vals = {'om_barcode_qty': new, 'picked': False}
            if not new and self._is_cluster(batch):
                vals.update(result_package_id=False, om_barcode_packed=False)
            line.write(vals)
            return self._feedback('success', self.env._(
                "%(product)s: %(qty)s", product=product.display_name, qty=self._fmt(new)),
                line_id=line.id, sound='none')
        return self._batch_answer(batch, self._try(set_qty), state)

    @api.model
    def _batch_ask_line_box(self, line, qty, state):
        picking, product = line.picking_id, line.product_id
        qty = line.product_uom_id._compute_quantity(qty, product.uom_id)
        state['pending_box'] = {
            'order_id': picking.id,
            'order': picking.name,
            'line_id': line.id,
            'product_id': product.id,
            'product_name': product.display_name,
            'qty': qty,
            'uom': product.uom_id.name,
            'lot_name': line.lot_id.name or line.lot_name or '',
            'expiry': False,
            'box': picking.om_barcode_box_id.name or '',
        }
        return self._feedback('success', self._batch_box_prompt(picking, qty), line_id=line.id, sound='ask')

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @api.model
    def _batch_short_orders(self, pickings):
        """The orders that are not complete, for the question before the validation."""
        orders = []
        for picking in pickings:
            scanned = {}
            for line in picking.move_line_ids:
                scanned[line.move_id] = scanned.get(line.move_id, 0.0) + line.product_uom_id._compute_quantity(
                    self._line_done(line), line.move_id.product_uom, round=False)
            started = any(scanned.values())
            lines = [{
                'product': move.product_id.display_name,
                'done': self._qty(scanned.get(move, 0.0), move.product_uom),
                'demand': self._qty(move.product_uom_qty, move.product_uom),
                'uom': move.product_uom.name,
            } for move in picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
                if move.product_uom.compare(scanned.get(move, 0.0), move.product_uom_qty) < 0]
            if lines:
                orders.append({
                    'id': picking.id,
                    'name': picking.name,
                    'partner': picking.partner_id.display_name or '',
                    'started': started,
                    'ask': started and picking.picking_type_id.create_backorder == 'ask',
                    'backorder': picking.picking_type_id.create_backorder != 'never',
                    'lines': lines,
                })
        return orders

    @api.model
    def batch_validate(self, batch_id, state=None, confirmed=False, no_backorder_ids=None):
        """Validate all the orders of the batch. Incomplete orders come back as a question first; the answer says
        for which ones no backorder is made. Orders without any scan leave the batch and stay to do."""
        batch = self._get_batch(batch_id)
        state = dict(state or {})

        def error(message):
            return self._batch_answer(batch, self._feedback('error', message), state)

        if batch.state == 'done':
            return self.batch_result(batch.id)
        if state.get('pending_box'):
            return error(self.env._("Scan the box of %s first.", state['pending_box']['product_name']))
        pickings = self._batch_pickings(batch)
        picking_type = batch.picking_type_id
        scanned = pickings.move_line_ids.filtered(lambda ml: ml.om_barcode_qty > 0)
        if not scanned and not any(ml.picked for ml in pickings.move_line_ids):
            return error(self.env._("Scan the products first."))
        if picking_type.om_barcode_require_dest and any(
                not ml.om_barcode_dest_scanned and ml.picking_id.location_dest_id.usage in ('internal', 'transit')
                for ml in scanned):
            return error(self.env._("Scan the destination location of the scanned products."))
        if picking_type.om_barcode_require_package:
            unpacked = scanned.filtered(lambda ml: not ml.result_package_id)
            if unpacked:
                return error(self.env._("Put the products of %s in a package.",
                                        ', '.join(unpacked.picking_id.mapped('name'))))
        orders = self._batch_short_orders(pickings)
        if orders and not confirmed:
            return self._batch_answer(batch, self._feedback('info', ''), state, question=orders)
        refused = pickings.filtered(lambda picking: picking.id in (no_backorder_ids or []))
        try:
            with self.env.cr.savepoint():
                if batch.state == 'draft':
                    batch.action_confirm()
                for line in scanned:
                    line.write({'quantity': line.om_barcode_qty, 'picked': True})
                if refused:
                    self.env['stock.backorder.confirmation']._check_less_quantities_than_expected(refused)
                # om_negative_dialog: with the negative stock app, its dialog instead of a refusal
                action = batch.with_context(
                    skip_backorder=True, picking_ids_not_to_backorder=refused.ids, om_negative_dialog=True,
                ).action_done()
        except UserError as exception:
            return error(str(exception.args[0]))
        result = self.batch_result(batch.id, pickings.ids)
        if isinstance(action, dict):
            result.update(action=action, order_ids=pickings.ids)
        return result

    @api.model
    def batch_result(self, batch_id, order_ids=None):
        """What became of the orders, by their ids: an order can leave the batch while it is validated."""
        batch = self.env['stock.picking.batch'].browse(batch_id)
        batch.check_access('read')
        if batch.state != 'done':
            return self._batch_answer(batch, self._feedback('info', ''), {})
        orders = self.env['stock.picking'].browse(order_ids or batch.picking_ids.ids).exists()
        orders.check_access('read')
        done = orders.filtered(lambda picking: picking.state == 'done')
        message = [self.env._("%(batch)s is done: %(count)s order(s).", batch=batch.name, count=len(done))]
        if done.backorder_ids:
            message.append(self.env._("Backorders: %s.", ', '.join(done.backorder_ids.mapped('name'))))
        left = orders.filtered(lambda picking: picking.state not in ('done', 'cancel'))
        if left:
            message.append(self.env._("Still to do, out of the batch: %s.", ', '.join(left.mapped('name'))))
        return {'type': 'success', 'message': ' '.join(message), 'done': True, 'sound': 'done'}
