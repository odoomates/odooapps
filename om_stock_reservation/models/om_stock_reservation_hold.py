import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import SQL, formatLang

_logger = logging.getLogger(__name__)


class OmStockReservationHold(models.Model):
    """ Stock promised until a date. Nothing is reserved on the stock itself: the quantity on hand and the reserved
    quantity do not change, the others can only reserve what is above the holds.
    """
    _name = 'om.stock.reservation.hold'
    _description = 'Stock Hold'
    _order = 'state, date_expiry, id'
    _check_company_auto = True

    partner_id = fields.Many2one('res.partner', 'Customer', required=True, index=True, ondelete='restrict')
    product_id = fields.Many2one(
        'product.product', required=True, index=True, ondelete='cascade', check_company=True,
        domain="[('is_storable', '=', True)]")
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    warehouse_id = fields.Many2one(
        'stock.warehouse', required=True, index=True, ondelete='cascade',
        default=lambda self: self.env.user._get_default_warehouse_id())
    company_id = fields.Many2one(related='warehouse_id.company_id', store=True)
    location_id = fields.Many2one(related='warehouse_id.lot_stock_id', string='Stock Location', store=True)
    quantity = fields.Float(digits='Product Unit', required=True)
    quantity_left = fields.Float(
        'Still Held', digits='Product Unit', readonly=True, copy=False,
        help="What an order of the customer has not used yet.")
    date_expiry = fields.Datetime(
        'Hold Until', required=True, copy=False, default=lambda self: self._default_date_expiry())
    user_id = fields.Many2one('res.users', 'Held by', readonly=True, default=lambda self: self.env.user)
    origin = fields.Char('Source Document')
    note = fields.Char()
    state = fields.Selection([
        ('active', 'Held'),
        ('used', 'Used by an Order'),
        ('released', 'Released'),
        ('expired', 'Expired'),
    ], 'Status', default='active', required=True, readonly=True, copy=False, index=True)

    _quantity_positive = models.Constraint('CHECK(quantity > 0)', "The quantity to hold must be positive.")
    _quantity_left_valid = models.Constraint(
        'CHECK(quantity_left IS NULL OR quantity_left >= 0)', "A hold cannot be negative.")

    @api.model
    def _default_date_expiry(self):
        return fields.Datetime.now() + timedelta(days=self.env.company.om_reservation_hold_days)

    @api.depends('partner_id', 'product_id')
    def _compute_display_name(self):
        for hold in self:
            hold.display_name = f"{hold._om_reservation_label()}: {hold.product_id.display_name}"

    @api.model
    def _get_active_domain(self):
        """ An expired hold holds nothing, even before the scheduled action releases it. """
        return [('state', '=', 'active'), ('date_expiry', '>', fields.Datetime.now())]

    def _om_reservation_label(self):
        """ Who the stock is held for, in the screens and in the log. """
        self.ensure_one()
        return self.env._("Hold for %s", self.partner_id.sudo().display_name)

    def _om_reservation_describe(self):
        """ One line for a dialog. """
        self.ensure_one()
        return self.env._(
            "%(quantity)s %(unit)s: %(hold)s, until %(date)s",
            quantity=formatLang(self.env, self.quantity_left, dp='Product Unit'),
            unit=self.uom_id.name,
            hold=self._om_reservation_label(),
            date=self.env['ir.qweb.field.datetime'].value_to_html(self.date_expiry, {'date_only': True}),
        )

    def _is_for(self, move):
        """ Whether the move may use this hold. """
        self.ensure_one()
        commercial_partner = self.partner_id.commercial_partner_id
        return commercial_partner == move._om_reservation_partner().commercial_partner_id

    def _get_own_keeps(self, keeps):
        """ The kept-back quantities this hold may take from: none, unless it belongs to a channel. """
        return keeps.browse()

    # ------------------------------------------------------------------
    # Life of a hold
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.update(state='active', quantity_left=vals.get('quantity', 0.0), user_id=self.env.uid)
        self._lock_stock(
            self.env['product.product'].browse({vals['product_id'] for vals in vals_list if vals.get('product_id')}),
            self.env['stock.warehouse'].browse({
                vals['warehouse_id'] for vals in vals_list if vals.get('warehouse_id')}))
        holds = super().create(vals_list)
        # A default warehouse is only known now; locking the same rows twice costs nothing.
        holds._lock_stock(holds.product_id, holds.warehouse_id)
        holds.warehouse_id._om_reservation_set_used()
        holds._check_stock()
        holds._check_date_expiry()
        for hold in holds:
            self.env['om.stock.reservation.log']._log(
                'hold', hold.product_id, hold.warehouse_id, hold.quantity, target=hold, reason=hold.note)
        holds._after_change()
        return holds

    def write(self, vals):
        if not self.env.su and vals.keys() & {'state', 'quantity_left', 'user_id'}:
            raise UserError(self.env._("Use the buttons to change the status of a hold."))
        if not vals.keys() & {'quantity', 'date_expiry', 'product_id', 'warehouse_id', 'partner_id'}:
            return super().write(vals)
        if vals.keys() & {'product_id', 'warehouse_id'} or ('partner_id' in vals and not self.env.su):
            raise UserError(self.env._("Release this hold and make a new one to change who or what it is for."))
        self._lock_stock(self.product_id, self.warehouse_id)
        if any(hold.state != 'active' for hold in self):
            raise UserError(self.env._("This hold is closed. Make a new one."))
        if 'quantity' not in vals:
            res = super().write(vals)
        else:
            for hold in self:
                left = hold.quantity_left + vals['quantity'] - hold.quantity
                if hold.uom_id.compare(left, 0.0) <= 0:
                    raise UserError(self.env._("Release the hold instead: nothing would be left of it."))
                super(OmStockReservationHold, hold).write({**vals, 'quantity_left': left})
            res = True
            self._check_stock()
        if 'date_expiry' in vals:
            self._check_date_expiry()
        self._after_change()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_active(self):
        if any(hold.state == 'active' for hold in self):
            raise UserError(self.env._("Release the hold before you delete it."))

    @api.model
    def _lock_stock(self, products, warehouses):
        """ Always the stock first, then the holds: the reservation of an order does the same. """
        self.env['om.stock.reservation']._lock(products, warehouses, touch=True)
        if self.ids:
            self.env.cr.execute(SQL(
                'SELECT id FROM om_stock_reservation_hold WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
                tuple(self.ids)))

    def _check_stock(self):
        Reservation = self.env['om.stock.reservation']
        for hold in self:
            warehouse, product = hold.warehouse_id, hold.product_id
            if not product.is_storable:
                raise UserError(self.env._(
                    "The stock of %s is not tracked: there is nothing to hold.", product.display_name))
            all_holds, keeps = Reservation._load_claims(product, warehouse)[warehouse.id, product.id]
            free = Reservation._get_free(warehouse, product, expired=False) \
                - sum((keeps - hold._get_own_keeps(keeps)).mapped('quantity')) \
                - sum((all_holds - hold).mapped('quantity_left'))
            if product.uom_id.compare(hold.quantity_left, max(free, 0.0)) > 0:
                raise UserError(self.env._(
                    "Only %(quantity)s %(unit)s of %(product)s can be held in %(warehouse)s: the rest is reserved, "
                    "held or kept back.",
                    quantity=formatLang(self.env, max(free, 0.0), dp='Product Unit'), unit=product.uom_id.name,
                    product=product.display_name, warehouse=warehouse.display_name))

    def _check_date_expiry(self):
        now = fields.Datetime.now()
        for hold in self:
            longest = hold.company_id.om_reservation_hold_days_max
            if hold.date_expiry <= now:
                raise UserError(self.env._("A hold must end in the future."))
            if longest and hold.date_expiry > now + timedelta(days=longest, hours=1) \
                    and not self.env['om.stock.reservation']._can_manage():
                raise UserError(self.env._("Stock can be held for %s days at most.", longest))

    def _after_change(self):
        self.env['product.product'].invalidate_model(['free_qty'])
        dates = set(self.filtered(lambda hold: hold.state == 'active').mapped('date_expiry'))
        if dates:
            self.env.ref('om_stock_reservation.ir_cron_release_holds').sudo()._trigger_list(list(dates))

    def _consume(self, quantity, move):
        """ An order the stock is held for reserved it: the hold gives way to the reservation. """
        for hold in self.sorted(lambda hold: (hold.date_expiry, hold.id)):
            used = min(quantity, hold.quantity_left)
            if hold.uom_id.compare(used, 0.0) <= 0:
                continue
            quantity -= used
            hold._lower(used, 'used', move)

    def _lower(self, quantity, action, move=None):
        """ Take a quantity out of the hold, for an order (`used`) or because the stock is gone (`lost`). """
        self.ensure_one()
        hold = self.sudo()
        left = hold.uom_id.round(hold.quantity_left - quantity)
        hold.write({
            'quantity_left': max(left, 0.0),
            **({'state': 'used' if action == 'used' else 'released'} if left <= 0 else {}),
        })
        self.env['om.stock.reservation.log']._log(
            action, hold.product_id, hold.warehouse_id, quantity, source=hold, target=move)
        self.env['product.product'].invalidate_model(['free_qty'])

    def _release(self, state='released', reason=None):
        """ Give the stock back, once, and to the orders that wait for it. """
        self = self.sudo()
        self._lock_stock(self.product_id, self.warehouse_id)
        self.invalidate_recordset(['state', 'quantity_left'])
        holds = self.filtered(lambda hold: hold.state == 'active')
        for hold in holds:
            self.env['om.stock.reservation.log']._log(
                state, hold.product_id, hold.warehouse_id, hold.quantity_left, source=hold, reason=reason)
        holds.write({'state': state, 'quantity_left': 0.0})
        holds._after_change()
        for warehouse, group in holds.grouped('warehouse_id').items():
            self.env['om.stock.reservation']._reserve_waiting(group.product_id, warehouse)
        return holds

    def action_release(self):
        self.check_access('write')
        self._release()

    def action_back_to_screen(self):
        """ The dialog saved the hold: show the product with it. """
        self.ensure_one()
        return self.env['om.stock.reservation.screen']._open(self.product_id, self.warehouse_id)

    @api.model
    def _cron_release_expired(self, limit=1000):
        """ Each hold is released in its own transaction. Safe to run twice, also at the same time. """
        domain = [('state', '=', 'active'), ('date_expiry', '<=', fields.Datetime.now())]
        holds = self.search(domain, limit=limit, order='date_expiry, id')
        self.env['ir.cron']._commit_progress(remaining=self.search_count(domain))
        for hold in holds:
            try:
                hold._release('expired')
                time_left = self.env['ir.cron']._commit_progress(1)
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                self.env.cr.rollback()
                _logger.info("The stock of hold %s is in use, it is released on the next run", hold.id)
                continue
            if not time_left:
                break
