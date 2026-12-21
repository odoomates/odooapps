from datetime import datetime, time, timedelta

from odoo import Command, api, fields, models
from odoo.tools import float_compare, float_is_zero

PO_STATUSES = [('1', 'Draft'), ('2', 'Pending'), ('3', 'Approved'), ('4', 'Declined'), ('5', 'Partially Received'),
               ('6', 'Closed')]
PO_DRAFT, PO_PENDING, PO_APPROVED, PO_DECLINED, PO_PARTIAL, PO_CLOSED = 1, 2, 3, 4, 5, 6
PO_OPEN = {PO_PENDING, PO_APPROVED, PO_PARTIAL}
PURCHASING = '1'
PO_INCLUDES = 'items,supplier,branch'
TOTAL_TOLERANCE = 0.05


class OmFoodicsSupplier(models.Model):
    _name = 'om.foodics.supplier'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Supplier'

    record_id = fields.Many2one('res.partner', string='Vendor', ondelete='cascade', index=True)
    code = fields.Char(readonly=True)
    owned = fields.Boolean(string='Made by the Import', readonly=True,
                           help="The vendor was made by the import and follows Foodics (its prices too). A contact "
                                "of Odoo linked by its e-mail or phone is not changed.")


class OmFoodicsPurchase(models.Model):
    """ A Foodics purchase order, or a purchase made without one, and its Odoo purchase order. """
    _name = 'om.foodics.purchase'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Purchase Order'
    _order = 'business_date desc, id desc'

    record_id = fields.Many2one('purchase.order', string='Purchase Order', ondelete='cascade', index=True)
    business_date = fields.Date(readonly=True, index=True)
    status = fields.Selection(PO_STATUSES, string='Foodics Status', readonly=True)
    direct = fields.Boolean(string='Purchase Without Order', readonly=True,
                            help="A purchase made in Foodics without a purchase order: received at once.")
    currency_id = fields.Many2one(related='backend_id.currency_id')
    foodics_total = fields.Monetary(readonly=True, help="The items and additional costs of Foodics, without taxes.")
    odoo_total = fields.Monetary(related='record_id.amount_untaxed', string='Odoo Untaxed Total')

    def _fdk_report_value(self):
        return self.foodics_total


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    purchase_auto_import = fields.Boolean(
        string='Import the Purchase Orders Every Day',
        help="The scheduled sync reads the purchase orders changed in Foodics: new ones are made, the quantities "
             "received in Foodics are received in Odoo.")
    purchase_updated_after = fields.Datetime(string='Purchase Orders Read Up To', readonly=True, copy=False)
    purchase_from = fields.Date(
        string='Purchase History From',
        help="Switch: the purchase orders of Foodics from this business day come too, also the closed ones. Empty: "
             "only the open purchase orders.")
    last_supplier_import = fields.Datetime(string='Suppliers Imported On', readonly=True, copy=False)
    switch_purchase_on = fields.Datetime(string='Purchases Queued On', readonly=True, copy=False)
    supplier_count = fields.Integer(compute='_compute_purchase_counts')
    purchase_count = fields.Integer(compute='_compute_purchase_counts')

    def _compute_purchase_counts(self):
        def count(model):
            return {backend.id: n for backend, n in self.env[model]._read_group(
                [('backend_id', 'in', self.ids)], ['backend_id'], ['__count'])}
        suppliers, purchases = count('om.foodics.supplier'), count('om.foodics.purchase')
        for backend in self:
            backend.supplier_count = suppliers.get(backend.id, 0)
            backend.purchase_count = purchases.get(backend.id, 0)

    def action_open_suppliers(self):
        return self._fdk_action('om.foodics.supplier', self.env._("Suppliers"), 'list')

    def action_open_purchases(self):
        return self._fdk_action('om.foodics.purchase', self.env._("Purchase Orders"), 'list')

    # ------------------------------------------------------------------
    # Syncs, operations, switch step and report
    # ------------------------------------------------------------------

    @api.model
    def _connector_syncs(self):
        return super()._connector_syncs() + [
            {'key': 'purchases', 'label': self.env._("Import the purchase orders"),
             'method': '_fdk_schedule_purchases', 'field': 'purchase_auto_import', 'interval_number': 1,
             'interval_type': 'days'},
        ]

    def _connector_operations(self):
        return super()._connector_operations() + [
            {'key': 'purchases', 'label': self.env._("Import the purchase orders"), 'supports_range': True,
             'help': self.env._("The purchase orders of the range (by business date), or the ones changed since "
                                "the last import, with what Foodics received.")},
        ]

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        if key == 'purchases':
            self.ensure_one()
            self._fdk_check_active()
            payload = {}
            if date_from or date_to:
                start = date_from or date_to
                payload = {'date_from': fields.Date.to_string(start),
                           'date_to': fields.Date.to_string(date_to or start)}
            return self._connector_enqueue('_connector_job_import_purchases', payload,
                                           name=self.env._("Import the purchase orders"))
        return super()._connector_run_operation(key, date_from=date_from, date_to=date_to, by=by)

    def _fdk_schedule_purchases(self):
        jobs = self.env['om.connector.job']
        for backend in self.filtered(lambda b: b.mode != 'switched' and b.state == 'connected'):
            jobs |= backend._connector_enqueue_once('_connector_job_import_purchases',
                                                    name=self.env._("Import the purchase orders"))
        return jobs

    def action_import_purchases(self):
        self._fdk_check_active()
        for backend in self:
            backend._connector_enqueue_once('_connector_job_import_purchases',
                                            name=self.env._("Import the purchase orders"))
        return self._fdk_notify(self.env._("The purchase orders import is queued."))

    def action_switch_purchases(self):
        """ Switch step: the suppliers, the open purchase orders (and the history chosen). """
        self._fdk_check_switch()
        for backend in self:
            backend._connector_enqueue('_connector_job_import_purchases', {'switch': True},
                                       name=self.env._("Import the open purchase orders"))
            backend.with_context(om_foodics_switching=True).switch_purchase_on = fields.Datetime.now()
        return self._fdk_notify(self.env._("The open purchase orders import is queued."))

    def _fdk_report_models(self):
        return super()._fdk_report_models() + ['om.foodics.supplier', 'om.foodics.purchase']

    # ------------------------------------------------------------------
    # Suppliers
    # ------------------------------------------------------------------

    def _fdk_inventory_imported(self):
        super()._fdk_inventory_imported()
        self._fdk_import_suppliers()

    def _fdk_import_suppliers(self):
        self.ensure_one()
        for data in self._fdk_client().list('suppliers', {'include': 'items'}):
            if data.get('deleted_at'):
                continue
            partner = self._fdk_supplier(data)
            for item in data.get('items') or []:
                self._fdk_vendor_price(partner, item)
        self.with_context(om_foodics_switching=True).last_supplier_import = fields.Datetime.now()

    def _fdk_supplier(self, data):
        """ The vendor of the Foodics supplier ``data``: linked, found by e-mail or phone, or created. """
        if not data or not data.get('id'):
            return self.env['res.partner']
        Binding = self.env['om.foodics.supplier']
        binding = Binding._connector_find(self, data['id'])
        if binding.record_id and 'email' not in data:
            return binding.record_id
        if 'email' not in data:
            data = self._fdk_client().get(f"suppliers/{data['id']}") or data
        values = {'name': data.get('name') or data.get('code') or data['id']}
        for field, key in (('email', 'email'), ('phone', 'phone')):
            if data.get(key):
                values[field] = data[key]
        partner, owned = binding.record_id, binding.owned
        if partner and owned:
            partner.sudo().write(values)
        elif not partner:
            partner = self._fdk_find_partner(values)
            if partner:
                if not partner.supplier_rank:
                    partner.sudo().supplier_rank = 1
            else:
                partner = self._fdk_new_supplier(data, values)
                owned = True
        Binding._connector_bind(self, data['id'], partner, {'name': values['name'], 'code': data.get('code'),
                                                            'owned': owned})
        return partner

    def _fdk_new_supplier(self, data, values):
        Partner = self.env['res.partner'].sudo()
        vals = {**values, 'is_company': True, 'supplier_rank': 1}
        if data.get('code'):
            vals['ref'] = data['code']
        partner = Partner.create(vals)
        if data.get('contact_name'):
            Partner.create({'name': data['contact_name'], 'parent_id': partner.id, 'type': 'contact'})
        return partner

    def _fdk_vendor_price(self, partner, item):
        """ The price of an item at a supplier made by the import (per unit of the product). """
        binding = self.env['om.foodics.inventory.item']._connector_find(self, item.get('id'))
        product = binding.record_id
        if not product:
            return
        pivot = item.get('pivot') or {}
        factor = float(pivot.get('order_to_storage_factor') or 1.0) or 1.0
        values = {'product_code': pivot.get('code') or False}
        if pivot.get('cost') is not None:
            values['price'] = binding._fdk_price(float(pivot['cost']) / factor, product)
        if pivot.get('minimum_order_quantity'):
            values['min_qty'] = binding._fdk_quantity(float(pivot['minimum_order_quantity']) * factor, product)
        Info = self.env['product.supplierinfo'].sudo()
        info = Info.search([('partner_id', '=', partner.id), ('product_tmpl_id', '=', product.product_tmpl_id.id),
                            ('product_id', 'in', [False, product.id])], limit=1)
        if info:
            owned = self.env['om.foodics.supplier'].search_count([
                ('backend_id', '=', self.id), ('record_id', '=', partner.id), ('owned', '=', True)], limit=1)
            if owned:
                info.write(values)
            return
        Info.create({**values, 'partner_id': partner.id, 'product_tmpl_id': product.product_tmpl_id.id,
                     'product_id': product.id, 'company_id': self.company_id.id})

    # ------------------------------------------------------------------
    # Purchase orders
    # ------------------------------------------------------------------

    def _connector_job_import_purchases(self, job):
        return job.backend._fdk_import_purchases(job.payload or {})

    def _fdk_import_purchases(self, payload=None):
        """ The Foodics purchase orders: of a range of business dates, the open ones (and the history
        chosen) for a switch, else the ones changed since the last import. """
        self.ensure_one()
        self._fdk_check_active()
        payload = payload or {}
        self._fdk_import_inventory()
        started = fields.Datetime.now()
        params = {'include': PO_INCLUDES}
        keep = self._fdk_purchase_filter(payload, params)
        count = 0
        for data in self._fdk_client().list('purchase_orders', params):
            if keep(data) and self._fdk_purchase_order(data):
                count += 1
        if not payload:
            self.with_context(om_foodics_switching=True).purchase_updated_after = started
        return self.env._("%(count)s purchase orders imported", count=count)

    def _fdk_purchase_filter(self, payload, params):
        """ Fill the query ``params`` of the purchase orders to read, give the test of the ones to keep. """
        def business_date(data):
            return fields.Date.to_date(data['business_date']) if data.get('business_date') else None
        if payload.get('switch'):
            start = self.purchase_from
            return lambda data: data.get('status') in PO_OPEN or bool(
                start and business_date(data) and business_date(data) >= start and data.get('status') != PO_DRAFT)
        if payload.get('date_from'):
            start, end = fields.Date.to_date(payload['date_from']), fields.Date.to_date(payload['date_to'])
            params.update({'filter[business_date_after]': fields.Date.to_string(start - timedelta(days=1)),
                           'filter[business_date_before]': fields.Date.to_string(end + timedelta(days=1))})
            return lambda data: bool(business_date(data) and start <= business_date(data) <= end)
        since = self.purchase_updated_after or datetime.combine(self.start_date or fields.Date.today(), time.min)
        params['filter[updated_after]'] = fields.Datetime.to_string(since - timedelta(days=1))
        start = self.start_date
        return lambda data: data.get('status') in PO_OPEN or not start or bool(
            business_date(data) and business_date(data) >= start)

    def _fdk_purchase_lines(self, items):
        """ The lines of a purchase order: quantities and costs of Foodics per order unit, in the unit of
        the product. """
        lines = []
        for item in items:
            product, binding = self._fdk_item_product(item)
            pivot = item.get('pivot') or {}
            if not product:
                self._fdk_mismatch('product', self.env._(
                    "The inventory item %(item)s of a purchase order is not in Odoo.",
                    item=item.get('name') or item.get('id')))
                continue
            factor = float(pivot.get('unit_to_storage_factor') or 1.0) or 1.0
            lines.append({
                'product': product,
                'quantity': binding._fdk_quantity(float(pivot.get('quantity') or 0.0) * factor, product),
                'received': binding._fdk_quantity(float(pivot.get('quantity_received') or 0.0) * factor, product),
                'price': binding._fdk_price(float(pivot.get('cost') or 0.0) / factor, product),
                'total': float(pivot.get('quantity') or 0.0) * float(pivot.get('cost') or 0.0),
            })
        return lines

    def _fdk_purchase_order(self, data):
        """ The Odoo purchase order of the Foodics purchase order ``data``: made once, confirmed once
        approved in Foodics, and received as far as Foodics received. """
        Binding = self.env['om.foodics.purchase']
        binding = Binding._connector_find(self, data.get('id'))
        status = data.get('status')
        order = binding.record_id
        if not order and status in (PO_DRAFT, PO_DECLINED):
            return order
        lines = self._fdk_purchase_lines(data.get('items') or [])
        if not order:
            if not lines:
                return order
            order = self._fdk_new_purchase(data, lines)
        elif status == PO_DECLINED:
            if order.state in ('draft', 'sent', 'to approve') or not any(order.order_line.mapped('qty_received')):
                order.sudo().button_cancel()
        elif order.state in ('draft', 'sent'):
            order.sudo().order_line = [Command.clear()] + self._fdk_purchase_line_commands(lines, data)
        if status in (PO_APPROVED, PO_PARTIAL, PO_CLOSED) and order.state in ('draft', 'sent'):
            order.sudo().button_confirm()
        if order.state == 'purchase':
            self._fdk_receive(order, lines, data)
        total = sum(line['total'] for line in lines) + float(data.get('additional_cost') or 0.0)
        self._fdk_purchase_check(order, binding, total, data)
        Binding._connector_bind(self, data['id'], order, {
            'name': data.get('reference') or data['id'], 'business_date': data.get('business_date'),
            'status': str(status) if status else False, 'foodics_total': total})
        return order

    def _fdk_purchase_line_commands(self, lines, data):
        planned = self._fdk_datetime(data.get('delivery_date')) or self._fdk_datetime(data.get('business_date')) \
            or fields.Datetime.now()
        return [Command.create({'product_id': line['product'].id, 'product_qty': line['quantity'],
                                'product_uom_id': line['product'].uom_id.id, 'price_unit': line['price'],
                                'date_planned': planned}) for line in lines]

    def _fdk_purchase_location(self, data):
        return self._fdk_stock_location((data.get('branch') or {}).get('id'))

    def _fdk_new_purchase(self, data, lines):
        partner = self._fdk_supplier(data.get('supplier') or {})
        if not partner:
            partner = self.env['res.partner'].sudo().create({'name': self.env._("Foodics Supplier"),
                                                              'supplier_rank': 1})
        vals = {
            'partner_id': partner.id, 'company_id': self.company_id.id,
            'origin': f"Foodics {data.get('reference') or data['id']}",
            'date_order': self._fdk_datetime(data.get('business_date')) or fields.Datetime.now(),
            'note': data.get('notes') or False,
            'order_line': self._fdk_purchase_line_commands(lines, data),
        }
        warehouse = self._fdk_purchase_location(data).warehouse_id
        if warehouse.in_type_id:
            vals['picking_type_id'] = warehouse.in_type_id.id
        if data.get('invoice_number'):
            vals['partner_ref'] = data['invoice_number']
        return self.env['purchase.order'].sudo().with_company(self.company_id).create(vals)

    def _fdk_receive(self, order, lines, data):
        """ Receive in Odoo what Foodics received and Odoo not yet; once the order is closed in Foodics,
        what is left to receive is cancelled. Dated when Foodics closed (or changed) the order. """
        to_receive = {}
        for line in lines:
            to_receive[line['product']] = to_receive.get(line['product'], 0.0) + line['received']
        for order_line in order.order_line:
            if order_line.product_id in to_receive:
                to_receive[order_line.product_id] -= order_line.qty_received
        moment = self._fdk_datetime(data.get('closed_at') or data.get('updated_at')) or fields.Datetime.now()
        pickings = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        done = self.env['stock.picking']
        for picking in pickings:
            moves = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            for move in moves:
                rounding = move.product_uom.rounding
                left = to_receive.get(move.product_id, 0.0)
                quantity = min(left, move.product_uom_qty) if float_compare(left, 0, precision_rounding=rounding) > 0 \
                    else 0.0
                move.quantity = quantity
                move.picked = not float_is_zero(quantity, precision_rounding=rounding)
                to_receive[move.product_id] = left - quantity
            if any(moves.mapped('picked')):
                moves.filtered(lambda m: not m.picked).quantity = 0
                picking.with_context(cancel_backorder=False, force_period_date=moment.date())._action_done()
                done |= picking
        if done:
            done.move_ids.filtered(lambda m: m.state == 'done').write({'date': moment})
            done.move_ids.move_line_ids.write({'date': moment})
            done.write({'date_done': moment})
        if data.get('status') == PO_CLOSED:
            order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')).sudo().action_cancel()
        over = [product.display_name for product, left in to_receive.items()
                if float_compare(left, 0, precision_rounding=product.uom_id.rounding) > 0
                and data.get('status') != PO_CLOSED]
        if over and not order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')):
            self._fdk_mismatch('other', self.env._(
                "%(order)s: Foodics received more than ordered of %(products)s.", order=order.name,
                products=', '.join(over)), reference=order.origin)

    def _fdk_purchase_check(self, order, binding, total, data):
        """ A mismatch when the Odoo order differs from Foodics (additional costs, unknown items), once per
        change of the Foodics total. """
        if binding and not float_compare(binding.foodics_total, total, precision_digits=2):
            return
        if abs(order.amount_untaxed - total) > TOTAL_TOLERANCE:
            self._fdk_mismatch('total', self.env._(
                "%(order)s: %(odoo)s in Odoo without taxes, %(foodics)s in Foodics (additional cost "
                "%(extra)s).", order=order.name, odoo=order.amount_untaxed, foodics=total,
                extra=float(data.get('additional_cost') or 0.0)), reference=order.origin)

    # ------------------------------------------------------------------
    # Purchases made without a purchase order (inventory transactions of type Purchasing)
    # ------------------------------------------------------------------

    def _fdk_stock_handled(self, data):
        handled = super()._fdk_stock_handled(data)
        if handled or str(data.get('type')) != PURCHASING:
            return handled
        Transaction = self.env['om.foodics.stock.transaction']
        values = {'name': self._fdk_stock_reference(data), 'kind': PURCHASING,
                  'business_date': data.get('business_date'),
                  'location_name': self._fdk_stock_location_name(data),
                  'backend_id': self.id, 'external_id': data['id'], 'sync_date': fields.Datetime.now()}
        purchase = (data.get('purchase_order') or {}).get('id')
        if purchase:
            reference = self.env['om.foodics.purchase']._connector_find(self, purchase).record_id.name or purchase
            return Transaction.create({**values, 'note': self.env._(
                "Received with the purchase order %(order)s.", order=reference)})
        order = self._fdk_direct_purchase(data)
        if not order:
            return Transaction
        return Transaction.create({**values, 'move_ids': [Command.set(order.picking_ids.move_ids.filtered(
            lambda m: m.state == 'done').ids)]})

    def _fdk_direct_purchase(self, data):
        """ A purchase made in Foodics without a purchase order: a confirmed purchase order, received. """
        Binding = self.env['om.foodics.purchase']
        key = f"purchasing:{data['id']}"
        order = Binding._connector_find(self, key).record_id
        if order:
            return order
        items = []
        for item in data.get('items') or []:
            pivot = item.get('pivot') or {}
            quantity = float(pivot.get('quantity') or 0.0)
            # the cost of a purchase line is its total: a cost per unit on the order
            unit_cost = float(pivot.get('cost') or 0.0) / quantity if quantity else 0.0
            items.append({'id': item.get('id'), 'pivot': {'quantity': quantity, 'quantity_received': quantity,
                                                          'cost': unit_cost, 'unit_to_storage_factor': 1}})
        order_data = {**data, 'items': items, 'status': PO_CLOSED, 'closed_at': data.get('posted_at')}
        lines = self._fdk_purchase_lines(items)
        if not lines:
            return order
        order = self._fdk_new_purchase(order_data, lines)
        order.sudo().button_confirm()
        self._fdk_receive(order, lines, order_data)
        total = sum(line['total'] for line in lines) + float(data.get('additional_cost') or 0.0)
        self._fdk_purchase_check(order, Binding, total, data)
        Binding._connector_bind(self, key, order, {
            'name': data.get('reference') or data['id'], 'business_date': data.get('business_date'),
            'status': str(PO_CLOSED), 'direct': True, 'foodics_total': total})
        return order
