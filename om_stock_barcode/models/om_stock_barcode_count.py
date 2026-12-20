from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

# Lines on one count screen.
COUNT_LIMIT = 500


class OmStockBarcode(models.AbstractModel):
    _inherit = 'om.stock.barcode'

    # ------------------------------------------------------------------
    # Inventory count
    # ------------------------------------------------------------------

    @api.model
    def get_count_locations(self):
        """Locations with a count due (cycle counts) or requested."""
        today = fields.Date.context_today(self)
        Quant = self.env['stock.quant']
        base = Domain('location_id.usage', 'in', ['internal', 'transit']) & Domain(
            'company_id', 'in', self.env.companies.ids) & Domain('om_count_list_id', '=', False)
        due = Quant._read_group(
            base & Domain('inventory_date', '<=', today) & Domain('quantity', '!=', 0),
            ['location_id'], ['__count'])
        requested = Quant._read_group(base & Domain('inventory_quantity_set', '=', True), ['location_id'], ['__count'])
        submitted = dict(Quant._read_group(
            base & Domain('om_count_status', '=', 'submitted'), ['location_id'], ['__count']))
        rows = {}
        for location, count in due:
            rows.setdefault(location, {'due': 0, 'counted': 0})['due'] = count
        for location, count in requested:
            rows.setdefault(location, {'due': 0, 'counted': 0})['counted'] = count
        scheduled = self.env['stock.location'].search(
            Domain('usage', '=', 'internal') & Domain('next_inventory_date', '<=', today)
            & Domain('company_id', 'in', self.env.companies.ids), limit=50)
        for location in scheduled:
            rows.setdefault(location, {'due': 0, 'counted': 0})
        result = [{
            'id': location.id,
            'name': location.complete_name,
            'due': values['due'],
            'counted': values['counted'],
            'submitted': submitted.get(location, 0),
            'next': fields.Date.to_string(location.next_inventory_date) if location.next_inventory_date else '',
        } for location, values in rows.items()]
        result.sort(key=lambda row: row['name'])
        return {
            'locations': result[:100],
            'lists': self._count_lists_data(self._my_count_lists()),
            'settings': self._settings(),
        }

    @api.model
    def _count_location(self, location_id):
        location = self.env['stock.location'].browse(location_id).exists()
        if not location or location.usage not in ('internal', 'transit'):
            raise UserError(self.env._("Scan an internal location to count it."))
        return location

    # ------------------------------------------------------------------
    # Who counts what
    # ------------------------------------------------------------------

    @api.model
    def _can_approve_count(self):
        return self.env.user.has_group('om_stock_barcode.group_om_count_approve')

    @api.model
    def _is_blind_count(self, company, review=False):
        """Whether the recorded quantities stay on the server. Who approves the counts sees them in the review."""
        return company.om_barcode_count_blind and not (review and self._can_approve_count())

    @api.model
    def _my_count_lists(self):
        domain = Domain('state', '=', 'open') & Domain('company_id', 'in', self.env.companies.ids)
        if not self._can_approve_count():
            domain &= Domain('user_ids', '=', False) | Domain('user_ids', 'in', self.env.uid)
        return self.env['om.stock.count.list'].search(domain, order='date, id', limit=100)

    @api.model
    def _count_lists_data(self, count_lists):
        return [{
            'id': count_list.id,
            'name': count_list.name,
            'date': fields.Date.to_string(count_list.date),
            'location': count_list.location_id.complete_name,
            'users': ', '.join(count_list.user_ids.mapped('name')),
            'lines': count_list.line_count,
            'counted': count_list.counted_count,
            'submitted': count_list.submitted_count,
        } for count_list in count_lists]

    @api.model
    def _get_count_list(self, count_list_id):
        count_list = self.env['om.stock.count.list'].browse(count_list_id).exists()
        if not count_list:
            raise UserError(self.env._("This count list does not exist anymore."))
        count_list.check_access('read')
        self.env['stock.quant'].check_access('write')
        if count_list.user_ids and self.env.user not in count_list.user_ids and not self._can_approve_count():
            raise UserError(self.env._("%(list)s is assigned to %(users)s.", list=count_list.name,
                                       users=', '.join(count_list.user_ids.mapped('name'))))
        return count_list

    @api.model
    def _count_scope(self, location_id, state):
        """What is counted: a location, or the count list of the screen. Returns (location, count list)."""
        if state.get('count_list_id'):
            count_list = self._get_count_list(state['count_list_id'])
            return count_list.location_id, count_list
        return self._count_location(location_id), self.env['om.stock.count.list']

    @api.model
    def _count_domain(self, location, count_list):
        if count_list:
            return Domain('om_count_list_id', '=', count_list.id)
        return (Domain('location_id', 'child_of', location.id) & Domain('company_id', 'in', self.env.companies.ids)
                & Domain('om_count_list_id', '=', False))

    # ------------------------------------------------------------------
    # Count data
    # ------------------------------------------------------------------

    @api.model
    def get_count(self, location_id, review=False):
        return self._count_data(self._count_location(location_id), review=review)

    @api.model
    def get_count_list(self, count_list_id, review=False):
        count_list = self._get_count_list(count_list_id)
        return self._count_data(count_list.location_id, count_list, review=review)

    @api.model
    def _count_data(self, location, count_list=None, review=False):
        Quant = self.env['stock.quant']
        company = (count_list or location).company_id or self.env.company
        blind = self._is_blind_count(company, review)
        domain = self._count_domain(location, count_list)
        if not count_list:
            domain &= Domain('quantity', '!=', 0) | Domain('inventory_quantity_set', '=', True)
        order = 'location_id, product_id, lot_id'
        quants = Quant.search(domain, order=order, limit=COUNT_LIMIT)
        total = len(quants)
        if total == COUNT_LIMIT:
            total = Quant.search_count(domain)
            if count_list and total > COUNT_LIMIT:
                # What is left to count first: a long list goes on as it is counted.
                quants = Quant.search(domain & Domain('inventory_quantity_set', '=', False), order=order,
                                      limit=COUNT_LIMIT) or quants
        lines = []
        for quant in quants:
            counted = quant.inventory_quantity if quant.inventory_quantity_set else None
            lines.append({
                'id': quant.id,
                'product': self._product_data(quant.product_id),
                'location': self._loc(quant.location_id),
                'lot': quant.lot_id.name or '',
                'package': quant.package_id.name or '',
                'quantity': None if blind else self._qty(quant.quantity, quant.product_uom_id),
                'counted': None if counted is None else self._qty(counted, quant.product_uom_id),
                'diff': None if blind else self._qty(quant.inventory_diff_quantity, quant.product_uom_id)
                if quant.inventory_quantity_set else 0,
                'uom': quant.product_uom_id.name,
                'outdated': quant.is_outdated,
                'status': quant.om_count_status or '',
                'first': None if blind or quant.om_count_status not in ('recounted', 'submitted')
                else self._qty(quant.om_count_first_quantity, quant.product_uom_id),
                'user': quant.user_id.name or '' if counted is not None else '',
            })
        counted = sum(1 for line in lines if line['counted'] is not None)
        if total > len(lines):
            counted = Quant.search_count(domain & Domain('inventory_quantity_set', '=', True))
        return {
            'location': self._loc(location),
            'list': {'id': count_list.id, 'name': count_list.name, 'state': count_list.state} if count_list else False,
            'lines': lines,
            'total': total,
            'counted': counted,
            'differences': None if blind else sum(
                1 for line in lines if line['counted'] is not None and line['diff']),
            'submitted': sum(1 for line in lines if line['status'] == 'submitted'),
            'blind': blind,
            'review': bool(review),
            'can_review': company.om_barcode_count_blind and self._can_approve_count(),
            'can_approve': self._can_approve_count(),
            'send': company.om_barcode_count_approval and not self._can_approve_count(),
            'settings': self._settings(),
        }

    @api.model
    def _count_answer(self, location, feedback, state, count_list=None):
        feedback.update(state=state, count=self._count_data(location, count_list, review=state.get('review')))
        return feedback

    @api.model
    def count_open(self, barcode):
        """The first scan of a count: the location to count."""
        res = self._resolve(barcode)
        location = res.get('location')
        if not location or location.usage not in ('internal', 'transit'):
            return self._feedback('error', self.env._("Scan an internal location to count it."))
        return {'type': 'success', 'message': location.complete_name, 'location_id': location.id}

    @api.model
    def count_scan(self, location_id, barcode, state=None):
        state = dict(state or {})
        location, count_list = self._count_scope(location_id, state)
        try:
            with self.env.cr.savepoint():
                feedback = self._count_scan(location, barcode, state, count_list)
        except UserError as error:
            feedback = self._feedback('error', str(error.args[0]))
        if feedback.get('location_id'):
            location = self.env['stock.location'].browse(feedback['location_id'])
        return self._count_answer(location, feedback, state, count_list)

    @api.model
    def _count_scan(self, root, barcode, state, count_list=None):
        res = self._resolve(barcode)
        current = self.env['stock.location'].browse(state.get('location_id') or root.id).exists() or root
        if res.get('location') and not res.get('product'):
            return self._count_scan_location(root, res['location'], state, count_list)
        if res.get('package') and not res.get('product'):
            package = res['package']
            state['package_id'] = package.id
            state['package_name'] = package.name
            return self._feedback('success', self.env._("Counting in package %s.", package.name), sound='location')
        pending = self.env['product.product'].browse(state.get('pending_product_id') or []).exists()
        product = res.get('product')
        lot_name = res.get('lot_name')
        qty = res.get('qty') or 1.0
        if not product and pending:
            product, lot_name, qty = pending, lot_name or barcode, state.get('pending_qty') or 1.0
        if not product and res.get('lots'):
            if len(res['lots'].product_id) > 1:
                return self._feedback('warning', self.env._(
                    "Several products have the lot %s: scan the product first.", res['lot_name']))
            product = res['lots'].product_id
        if not product:
            return self._feedback('error', self.env._("Unknown barcode: %s", barcode))
        return self._count_scan_product(current, product, qty, self._clean_lot_name(lot_name), state, count_list)

    @api.model
    def _count_scan_location(self, root, location, state, count_list=None):
        if location.usage not in ('internal', 'transit'):
            return self._feedback('error', self.env._("%s is not an internal location.", location.complete_name))
        inside = location._child_of(root)
        if count_list and not inside:
            for key in ('location_id', 'location_name', 'package_id', 'pending_product_id'):
                state.pop(key, None)
            return self._feedback('error', self.env._(
                "%(location)s is not in this count list.", location=location.complete_name))
        state['location_id'] = location.id
        state['location_name'] = location.complete_name
        state.pop('package_id', None)
        state.pop('pending_product_id', None)
        message = self.env._("Counting in %s.", location.complete_name)
        if inside:
            return self._feedback('success', message, sound='location')
        # Another place altogether: the count moves there.
        return self._feedback('success', message, sound='location', location_id=location.id)

    @api.model
    def _count_scan_product(self, current, product, qty, lot_name, state, count_list=None):
        if not product.is_storable:
            return self._feedback('error', self.env._("%s is not tracked in stock.", product.display_name))
        if count_list and count_list.state != 'open':
            raise UserError(self.env._("%s is not open anymore: there is nothing left to count.", count_list.name))
        if count_list and not self._in_count_list(count_list, product):
            return self._feedback('error', self.env._("%s is not in this count list.", product.display_name))
        if product.tracking in ('lot', 'serial') and not lot_name:
            state.update(pending_product_id=product.id, pending_product_name=product.display_name, pending_qty=qty)
            if product.tracking == 'serial':
                message = self.env._("Scan the serial number of %s.", product.display_name)
            else:
                message = self.env._("Scan the lot number of %s.", product.display_name)
            return self._feedback('warning', message, sound='ask')
        for key in ('pending_product_id', 'pending_product_name', 'pending_qty'):
            state.pop(key, None)
        lot = self.env['stock.lot']
        if lot_name:
            lot = lot.search(Domain('name', '=', lot_name) & Domain('product_id', '=', product.id)
                             & Domain('company_id', 'in', [current.company_id.id, False]), limit=1)
        if count_list and not state.get('location_id'):
            # The place was not scanned: it is known when the list has the product in one place only.
            lines = count_list.quant_ids.filtered(
                lambda quant: quant.product_id == product and (not lot or quant.lot_id == lot))
            if len(lines.location_id) != 1:
                return self._feedback('warning', self.env._(
                    "Scan the location where you count %s first.", product.display_name))
            current = lines.location_id
        if lot_name and not lot:
            lot = lot.create({'name': lot_name, 'product_id': product.id, 'company_id': current.company_id.id})
        return self._count_add(current, product, lot, qty, state, count_list)

    @api.model
    def _count_add(self, current, product, lot, qty, state, count_list=None):
        """Add the scanned quantity to the line of the product in this place, or make the line."""
        package = self.env['stock.package'].browse(state.get('package_id') or []).exists()
        Quant = self.env['stock.quant'].with_context(inventory_mode=True)
        quant = Quant.search(
            Domain('product_id', '=', product.id) & Domain('location_id', '=', current.id)
            & Domain('lot_id', '=', lot.id) & Domain('package_id', '=', package.id)
            & Domain('owner_id', '=', False), limit=1)
        if quant:
            self._check_count_line(quant, count_list)
        counted = (quant.inventory_quantity if quant.inventory_quantity_set else 0.0) + qty
        warning = False
        if product.tracking == 'serial':
            if qty != 1 or counted > 1:
                return self._feedback('error', self.env._("Serial number %s is already counted.", lot.name))
            elsewhere = self.env['stock.quant'].search(
                Domain('lot_id', '=', lot.id) & Domain('quantity', '>', 0)
                & Domain('location_id.usage', 'in', ['internal', 'transit'])
                & Domain('location_id', '!=', current.id), limit=1)
            if elsewhere:
                warning = self.env._("Serial number %(lot)s is recorded in %(location)s.",
                                     lot=lot.name, location=elsewhere.location_id.complete_name)
        if quant:
            self._count_write(quant, counted, go_on=True)
        else:
            quant = Quant.create({
                'product_id': product.id,
                'location_id': current.id,
                'lot_id': lot.id,
                'package_id': package.id,
                'inventory_quantity': counted,
                'user_id': self.env.uid,
            })
            if count_list:
                quant.om_count_list_id = count_list
        state['last_quant_id'] = quant.id
        message = self.env._("%(product)s: %(qty)s counted", product=product.display_name,
                             qty=self._fmt(counted))
        if warning:
            return self._feedback('warning', message + '. ' + warning, quant_id=quant.id)
        return self._feedback('success', message, quant_id=quant.id)

    @api.model
    def _in_count_list(self, count_list, product):
        """A product found in a place where it is not recorded still belongs to a list without product filter."""
        if not (count_list.category_ids or count_list.abc_class or count_list.never_counted or count_list.max_lines):
            return True
        return product in count_list.quant_ids.product_id

    @api.model
    def _check_count_line(self, quant, count_list=None):
        """A line is counted in one place only, and not changed anymore once it waits for its approval."""
        quant_list = quant.om_count_list_id
        if quant_list and quant_list != count_list:
            raise UserError(self.env._("%(product)s is counted in the list %(list)s.",
                                       product=quant.product_id.display_name, list=quant_list.sudo().name))
        if quant.om_count_status == 'submitted' and not self._can_approve_count():
            raise UserError(self.env._(
                "The count of %s is waiting for its approval.", quant.product_id.display_name))

    @api.model
    def _count_write(self, quant, counted, go_on=False):
        """Set the counted quantity. ``go_on``: it adds to what was counted before. Stock that moved since then must
        stay a conflict: comparing the whole count with the stock of now would forget the move."""
        recorded = quant.quantity
        if go_on and quant.inventory_quantity_set:
            recorded = quant.inventory_quantity - quant.inventory_diff_quantity
        quant.write({'inventory_quantity': counted, 'user_id': self.env.uid})
        if quant.product_uom_id.compare(recorded, quant.quantity):
            quant.inventory_diff_quantity = counted - recorded
        if quant.om_count_status == 'recount':
            quant.om_count_status = 'recounted'

    @api.model
    def count_set_qty(self, location_id, quant_id, qty, state=None, delta=None, seen=None):
        """Type a counted quantity, or add ``delta`` to it. ``seen`` is the counted quantity on the screen of the
        user, {'counted': quantity or None}: when somebody else counted in the meantime nothing is overwritten."""
        state = dict(state or {})
        location, count_list = self._count_scope(location_id, state)
        quant = self.env['stock.quant'].with_context(inventory_mode=True).browse(quant_id).exists()
        try:
            with self.env.cr.savepoint():
                if not quant:
                    raise UserError(self.env._("This line is not in the count anymore."))
                self._check_count_line(quant, count_list)
                if seen is not None:
                    self._check_count_seen(quant, seen.get('counted'))
                if delta is not None:
                    qty = (quant.inventory_quantity if quant.inventory_quantity_set else 0.0) + float(delta)
                if qty is None or qty is False or qty == '':
                    quant.action_clear_inventory_quantity()
                else:
                    qty = max(float(qty), 0.0)
                    if quant.product_id.tracking == 'serial' and qty > 1:
                        raise UserError(self.env._("A serial number is for one unit only."))
                    self._count_write(quant, qty, go_on=delta is not None)
                feedback = self._feedback('success', '', quant_id=quant.id, sound='none')
        except UserError as error:
            feedback = self._feedback('error', str(error.args[0]))
        return self._count_answer(location, feedback, state, count_list)

    @api.model
    def _check_count_seen(self, quant, seen):
        counted = quant.inventory_quantity if quant.inventory_quantity_set else None
        if (counted is None) == (seen is None) and (
                counted is None or quant.product_uom_id.compare(counted, float(seen)) == 0):
            return
        if counted is None:
            raise UserError(self.env._("The count of %s was cleared in the meantime. Enter it again.",
                                       quant.product_id.display_name))
        raise UserError(self.env._(
            "%(user)s counted %(qty)s of %(product)s in the meantime: your quantity is not saved.",
            user=quant.user_id.name or self.env._("Somebody"), qty=self._fmt(counted),
            product=quant.product_id.display_name))

    @api.model
    def _count_recount(self, quants):
        """Lines to count a second time: the first count is kept aside and the line is open again."""
        for quant in quants:
            first = quant.inventory_quantity
            user = quant.user_id
            quant.action_clear_inventory_quantity()
            quant.write({'om_count_status': 'recount', 'om_count_first_quantity': first, 'user_id': user.id})

    @api.model
    def _count_far(self, quants):
        """Counted lines beyond the tolerance of their company, not counted a second time yet."""
        def is_far(quant):
            company = quant.company_id
            if not company.om_barcode_count_recount or quant.om_count_status:
                return False
            recorded = quant.inventory_quantity - quant.inventory_diff_quantity
            allowed = abs(recorded) * max(company.om_barcode_count_tolerance, 0.0) / 100
            return quant.product_uom_id.compare(abs(quant.inventory_diff_quantity), allowed) > 0
        return quants.filtered(is_far)

    @api.model
    def count_again(self, location_id, quant_id, state=None):
        """Who approves sends one line back to be counted again."""
        state = dict(state or {})
        location, count_list = self._count_scope(location_id, state)
        quant = self.env['stock.quant'].with_context(inventory_mode=True).browse(quant_id).exists()
        if not self._can_approve_count():
            feedback = self._feedback('error', self.env._("You are not allowed to approve counts."))
        elif not quant or not quant.inventory_quantity_set:
            feedback = self._feedback('error', self.env._("This line is not counted."))
        else:
            self._count_recount(quant)
            feedback = self._feedback('success', self.env._(
                "%s must be counted again.", quant.product_id.display_name), quant_id=quant.id, sound='none')
        return self._count_answer(location, feedback, state, count_list)

    @api.model
    def count_apply(self, location_id, state=None):
        state = dict(state or {})
        location, count_list = self._count_scope(location_id, state)
        Quant = self.env['stock.quant'].with_context(inventory_mode=True)
        domain = self._count_domain(location, count_list)
        quants = Quant.search(domain & Domain('inventory_quantity_set', '=', True))

        def answer(feedback):
            return self._count_answer(location, feedback, state, count_list)

        if not quants:
            return answer(self._feedback('error', self.env._("Count some products first.")))
        far = self._count_far(quants)
        if far:
            self._count_recount(far)
        again = Quant.search_count(
            domain & Domain('om_count_status', '=', 'recount') & Domain('inventory_quantity_set', '=', False))
        if again:
            return answer(self._feedback('warning', self.env._(
                "%s line(s) are too far from the recorded quantity: count them again.", again), sound='ask'))
        companies = quants.company_id
        if not self._can_approve_count():
            if any(company.om_barcode_count_approval for company in companies):
                return answer(self._count_submit(quants))
            outdated = quants.filtered('is_outdated')
            if outdated and (any(company.om_barcode_count_blind for company in companies)
                             or not self.env['stock.inventory.conflict'].has_access('create')):
                # the window to decide on a conflict is for the inventory administrators only, and shows the recorded
                # quantity
                products = ', '.join(outdated.product_id.mapped('display_name'))
                outdated.action_clear_inventory_quantity()
                return answer(self._feedback('warning', self.env._(
                    "Stock moved while you were counting. Count again: %s", products)))
        if count_list:
            quants = quants.with_context(inventory_name=count_list.name)
        try:
            with self.env.cr.savepoint():
                differences = len(quants.filtered(lambda q: q.inventory_diff_quantity))
                action = quants.action_apply_inventory()
        except UserError as error:
            return answer(self._feedback('error', str(error.args[0])))
        if isinstance(action, dict):
            return answer(self._feedback('info', '')) | {'action': action}
        blind = any(company.om_barcode_count_blind for company in companies)
        if blind and not (state.get('review') and self._can_approve_count()):
            message = self.env._("Count applied: %s line(s).", len(quants))
        else:
            message = self.env._("Count applied: %(count)s line(s), %(diff)s difference(s).",
                                 count=len(quants), diff=differences)
        return answer(self._feedback('success', message, sound='done', applied=True))

    @api.model
    def _count_submit(self, quants):
        new = quants.filtered(lambda quant: quant.om_count_status != 'submitted')
        if not new:
            return self._feedback('info', self.env._("This count is waiting for its approval."))
        new.write({'om_count_status': 'submitted'})
        return self._feedback('success', self.env._(
            "Sent for approval: %s line(s).", len(new)), sound='done', applied=True)
