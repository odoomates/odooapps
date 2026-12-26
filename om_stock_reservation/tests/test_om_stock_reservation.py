from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.om_stock_reservation.models.om_stock_reservation import OmStockReservation


class ReservationCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Reservation Company'})
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.customers = cls.env.ref('stock.stock_location_customers')
        cls.desk, cls.chair = cls.env['product.product'].create([
            {'name': 'Desk', 'is_storable': True}, {'name': 'Chair', 'is_storable': True}])
        cls.unit = cls.desk.uom_id
        cls.dozen = cls.env.ref('uom.product_uom_dozen')
        cls.anna, cls.bert, cls.carl = cls.env['res.partner'].create([
            {'name': 'Anna'}, {'name': 'Bert'}, {'name': 'Carl'}])
        cls.user = new_test_user(
            cls.env, login='reservation_user', groups='stock.group_stock_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.manager = new_test_user(
            cls.env, login='reservation_manager', groups='stock.group_stock_manager',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.Hold = cls.env['om.stock.reservation.hold']
        cls.Log = cls.env['om.stock.reservation.log']

    @classmethod
    def _add_stock(cls, product, quantity, location=None, **kwargs):
        cls.env['stock.quant']._update_available_quantity(product, location or cls.stock, quantity, **kwargs)

    @classmethod
    def _delivery(cls, partner, quantity, product=None, reserve=True, warehouse=None, uom=None, **kwargs):
        warehouse = warehouse or cls.warehouse
        picking = cls.env['stock.picking'].create({
            'picking_type_id': warehouse.out_type_id.id,
            'partner_id': partner.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': cls.customers.id,
            'move_ids': [Command.create({
                'product_id': (product or cls.desk).id,
                'product_uom_qty': quantity,
                'uom_id': (uom or cls.unit).id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': cls.customers.id,
            })],
            **kwargs,
        })
        if not reserve:
            picking.picking_type_id.reservation_method = 'manual'
        picking.action_confirm()
        return picking

    @classmethod
    def _hold(cls, partner, quantity, product=None, **kwargs):
        return cls.env['om.stock.reservation.hold'].create({
            'partner_id': partner.id, 'product_id': (product or cls.desk).id, 'warehouse_id': cls.warehouse.id,
            'quantity': quantity, **kwargs})

    @classmethod
    def _keep(cls, quantity, product=None, **kwargs):
        return cls.env['om.stock.reservation.keep'].create({
            'product_id': (product or cls.desk).id, 'warehouse_id': cls.warehouse.id, 'quantity': quantity, **kwargs})

    def _reserved(self, picking):
        return sum(picking.move_ids.move_line_ids.mapped('quantity_product_uom'))

    def _check_quants(self, product=None):
        """ What is reserved on the stock is what the transfers reserved, and never more than there is. """
        product = product or self.desk
        self.env.flush_all()
        quants = self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id.usage', '=', 'internal')])
        lines = self.env['stock.move.line'].search([
            ('product_id', '=', product.id), ('state', 'not in', ['done', 'cancel']),
            ('location_id.usage', '=', 'internal')])
        self.assertEqual(sum(quants.mapped('reserved_quantity')), sum(lines.mapped('quantity_product_uom')))
        for quant in quants:
            self.assertLessEqual(quant.reserved_quantity, quant.quantity)


@tagged('post_install', '-at_install')
class TestOmStockReservation(ReservationCommon):

    # ------------------------------------------------------------------
    # Holds
    # ------------------------------------------------------------------

    def test_unused_changes_nothing(self):
        self._add_stock(self.desk, 10)
        picking = self._delivery(self.anna, 12)
        self.assertEqual(self._reserved(picking), 10)
        self.assertFalse(self.warehouse.om_reservation_used)

    def test_hold_lowers_free_not_on_hand(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 6)
        self.assertEqual((self.desk.qty_available, self.desk.free_qty), (10, 4))
        self.assertIn(self.desk, self.env['product.product'].search([('free_qty', '=', 4)]))
        self.assertNotIn(self.desk, self.env['product.product'].search([('free_qty', '=', 10)]))
        picking = self._delivery(self.bert, 8)
        self.assertEqual(self._reserved(picking), 4)
        self.assertIn('6', picking.om_reservation_info)
        self.assertEqual(hold.quantity_left, 6)
        self._check_quants()

    def test_hold_is_for_its_customer(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 6)
        contact = self.env['res.partner'].create({'name': 'Warehouse of Anna', 'parent_id': self.anna.id})
        picking = self._delivery(contact, 4)
        self.assertEqual(self._reserved(picking), 4)
        self.assertEqual((hold.quantity_left, hold.state), (2, 'active'))
        picking = self._delivery(self.anna, 8)
        self.assertEqual(self._reserved(picking), 6)
        self.assertEqual((hold.quantity_left, hold.state), (0, 'used'))
        self._check_quants()

    def test_hold_at_most_free(self):
        self._add_stock(self.desk, 10)
        self._delivery(self.bert, 3)
        self._keep(2)
        with self.assertRaises(UserError):
            self._hold(self.anna, 6)
        hold = self._hold(self.anna, 5)
        with self.assertRaises(UserError):
            hold.quantity = 6
        with self.assertRaises(UserError):
            hold.product_id = self.chair
        hold.quantity = 4
        self.assertEqual(hold.quantity_left, 4)

    def test_hold_release_serves_waiting_order(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 10)
        picking = self._delivery(self.bert, 8)
        self.assertFalse(self._reserved(picking))
        hold.with_user(self.user).action_release()
        self.assertEqual(hold.state, 'released')
        self.assertEqual(self._reserved(picking), 8)
        hold.action_release()
        self.assertEqual(self.Log.search_count([
            ('action', '=', 'released'), ('product_id', '=', self.desk.id)]), 1)
        with self.assertRaises(UserError):
            hold.quantity = 3

    def test_hold_expiry(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 10)
        picking = self._delivery(self.bert, 8)
        later = fields.Datetime.now() + timedelta(days=4)
        with patch.object(fields.Datetime, 'now', lambda: later), \
                patch.object(self.env.registry['ir.cron'], '_commit_progress', lambda *args, **kwargs: 1):
            self.env['product.product'].invalidate_model(['free_qty'])
            self.assertEqual(self.desk.free_qty, 10, "An expired hold holds nothing, even before the job ran")
            self.Hold._cron_release_expired()
            self.assertEqual((hold.state, hold.quantity_left), ('expired', 0))
            self.assertEqual(self._reserved(picking), 8)
            self.Hold._cron_release_expired()
        self.assertEqual(self.Log.search_count([
            ('action', '=', 'expired'), ('product_id', '=', self.desk.id)]), 1)

    def test_hold_dates(self):
        self._add_stock(self.desk, 10)
        far = fields.Datetime.now() + timedelta(days=60)
        with self.assertRaises(UserError):
            self._hold(self.anna, 1, date_expiry=fields.Datetime.now() - timedelta(hours=1))
        values = {'partner_id': self.anna.id, 'product_id': self.desk.id, 'warehouse_id': self.warehouse.id,
                  'quantity': 1, 'date_expiry': far}
        with self.assertRaises(UserError):
            self.Hold.with_user(self.user).create(values)
        self.assertTrue(self.Hold.with_user(self.manager).create(values))

    def test_hold_status_not_by_hand(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 5).with_user(self.user)
        with self.assertRaises(UserError):
            hold.quantity_left = 1
        with self.assertRaises(UserError):
            hold.state = 'used'

    def test_hold_follows_lost_stock(self):
        self._add_stock(self.desk, 10)
        old, new = self._hold(self.anna, 4), self._hold(self.bert, 4)
        quant = self.env['stock.quant'].search([
            ('product_id', '=', self.desk.id), ('location_id', '=', self.stock.id)])
        quant.with_context(inventory_mode=True).inventory_quantity = 5
        quant.action_apply_inventory()
        self.assertEqual((old.quantity_left, new.quantity_left), (4, 1))
        self.assertEqual(self.Log.search([('action', '=', 'lost')], limit=1).quantity, 3)

    def test_hold_does_not_stop_moves_inside_the_stock(self):
        shelf = self.env['stock.location'].create({'name': 'Shelf', 'location_id': self.stock.id})
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 10)
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.int_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': shelf.id,
            'move_ids': [Command.create({
                'product_id': self.desk.id, 'product_uom_qty': 10, 'location_id': self.stock.id,
                'location_dest_id': shelf.id})],
        })
        picking.action_confirm()
        picking.action_assign()
        self.assertEqual(self._reserved(picking), 10)
        picking.button_validate()
        self.assertEqual((picking.state, hold.quantity_left), ('done', 10))
        self.assertFalse(self._reserved(self._delivery(self.bert, 5)))

    def test_hold_other_warehouse_and_company(self):
        other = self.env['stock.warehouse'].create({
            'name': 'Second', 'code': 'SEC', 'company_id': self.company.id})
        self._add_stock(self.desk, 10)
        self._add_stock(self.desk, 10, location=other.lot_stock_id)
        self._hold(self.anna, 10)
        self.assertEqual(self._reserved(self._delivery(self.bert, 8, warehouse=other)), 8)
        self.assertEqual(self.desk.with_context(warehouse_id=other.id).free_qty, 2)
        self.assertEqual(self.desk.with_context(warehouse_id=self.warehouse.id).free_qty, 0)
        stranger = new_test_user(self.env, login='stranger', groups='stock.group_stock_user',
                                 company_id=self.env.ref('base.main_company').id)
        self.assertFalse(self.Hold.with_user(stranger).with_context(allowed_company_ids=stranger.company_ids.ids).search([
            ('product_id', '=', self.desk.id)]))

    def test_chain_is_not_limited(self):
        """ In a delivery in two steps the holds act on the first one: the rest was picked for its order. """
        self.warehouse.delivery_steps = 'pick_ship'
        self._add_stock(self.desk, 10)
        self._hold(self.anna, 6)
        reference = self.env['stock.reference'].create({'name': 'Order of Bert'})
        self.env['stock.rule'].run([self.env['stock.rule'].Procurement(
            self.desk, 10, self.unit, self.customers, 'Desk', 'Order of Bert', self.company,
            {'warehouse_id': self.warehouse, 'reference_ids': reference, 'partner_id': self.bert.id})])
        pick = reference.move_ids.filtered(lambda move: move.location_id == self.stock)
        self.assertEqual(sum(pick.move_line_ids.mapped('quantity')), 4)
        pick.picked = True
        pick._action_done()
        ship = reference.move_ids.filtered(lambda move: move.location_dest_id == self.customers)
        self.assertEqual(sum(ship.move_line_ids.mapped('quantity')), 4)

    # ------------------------------------------------------------------
    # Kept-back quantities
    # ------------------------------------------------------------------

    def test_keep_back(self):
        self._add_stock(self.desk, 10)
        self._keep(4)
        self.assertEqual(self.desk.free_qty, 6)
        picking = self._delivery(self.anna, 8)
        self.assertEqual(self._reserved(picking), 6)
        self.assertTrue(picking.om_reservation_kept)
        with self.assertRaises(UserError):
            picking.with_user(self.user)._om_reservation_use_kept('I want it')
        # A context sent by a browser does not open the kept-back stock.
        picking.with_user(self.user).with_context(om_reservation_plan={'ignore_keeps': True}).action_assign()
        self.assertEqual(self._reserved(picking), 6)
        picking.with_user(self.manager)._om_reservation_use_kept('Urgent')
        self.assertEqual(self._reserved(picking), 8)
        log = self.Log.search([('action', '=', 'kept')], limit=1)
        self.assertEqual((log.quantity, log.reason, log.user_id), (2, 'Urgent', self.manager))
        self._check_quants()

    def test_keep_for_a_channel(self):
        shop_type = self.warehouse.out_type_id.copy({'name': 'Shop', 'sequence_code': 'SHOP'})
        self._add_stock(self.desk, 10)
        self._keep(4, picking_type_ids=[Command.set(shop_type.ids)])
        self.assertEqual(self._reserved(self._delivery(self.anna, 10)), 6)
        self.assertEqual(self._reserved(self._delivery(self.bert, 3, picking_type_id=shop_type.id)), 3)
        self._check_quants()

    # ------------------------------------------------------------------
    # Who comes first
    # ------------------------------------------------------------------

    def _waiting(self, *quantities, **kwargs):
        return [self._delivery(partner, quantity, **kwargs) for partner, quantity in zip(
            (self.anna, self.bert, self.carl), quantities, strict=False)]

    def _receive(self, quantity, product=None):
        product = product or self.desk
        move = self.env['stock.move'].create({
            'product_id': product.id, 'product_uom_qty': quantity, 'uom_id': product.uom_id.id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id, 'location_dest_id': self.stock.id})
        move._action_confirm()
        move.quantity = quantity
        move.picked = True
        move._action_done()
        move._trigger_assign()

    def test_priority_rules(self):
        self.env['om.stock.reservation.rule'].create([
            {'name': 'Bert', 'points': 10, 'partner_ids': [Command.set(self.bert.ids)]},
            {'name': 'Soon', 'points': 5, 'use_deadline': True, 'deadline_days': 2},
        ])
        self.warehouse.om_reservation_sharing = 'priority'
        anna, bert, carl = self._waiting(6, 6, 6)
        carl.move_ids.date_deadline = fields.Datetime.now() + timedelta(days=1)
        anna.move_ids.date_deadline = fields.Datetime.now() + timedelta(days=9)
        self._receive(10)
        self.assertEqual([self._reserved(picking) for picking in (anna, bert, carl)], [0, 6, 4])
        self._check_quants()

    def test_scheduler_looks_at_all_orders(self):
        """ The scheduler of Odoo reserves by date; an important order with a later date still comes first. """
        self.env['om.stock.reservation.rule'].create({
            'name': 'Bert', 'partner_ids': [Command.set(self.bert.ids)]})
        self.warehouse.om_reservation_sharing = 'priority'
        anna, bert = self._waiting(6, 6)
        anna.move_ids.reservation_date = fields.Date.today() - timedelta(days=5)
        self._add_stock(self.desk, 6)
        with patch('odoo.addons.om_stock_reservation.models.stock_rule.BATCH', 1):
            self.env['stock.rule']._run_scheduler_tasks(company_id=self.company.id)
        self.assertEqual([self._reserved(anna), self._reserved(bert)], [0, 6])

    def test_proportion(self):
        self.warehouse.om_reservation_sharing = 'proportion'
        pickings = self._waiting(10, 20, 30)
        self._receive(31)
        self.assertEqual([self._reserved(picking) for picking in pickings], [5, 10, 16])
        self.assertEqual(sum(map(self._reserved, pickings)), 31)
        self._receive(40)
        self.assertEqual([self._reserved(picking) for picking in pickings], [10, 20, 30])
        self._check_quants()

    def test_proportion_units(self):
        """ An order in dozens gets whole dozens, the sum stays within the stock. """
        self.warehouse.om_reservation_sharing = 'proportion'
        dozens = self._delivery(self.anna, 2, uom=self.dozen)
        units = self._delivery(self.bert, 24)
        self._receive(30)
        self.assertEqual(self._reserved(dozens), 12)
        self.assertEqual(self._reserved(units), 18)
        self._check_quants()

    def test_proportion_serial_and_hold(self):
        self.warehouse.om_reservation_sharing = 'proportion'
        phone = self.env['product.product'].create({'name': 'Phone', 'is_storable': True, 'tracking': 'serial'})
        pickings = self._waiting(3, 3, product=phone)
        for number in range(5):
            lot = self.env['stock.lot'].create({'name': f'SN{number}', 'product_id': phone.id})
            self._add_stock(phone, 1, lot_id=lot)
        self._hold(self.carl, 1, product=phone)
        (pickings[0] | pickings[1]).move_ids._action_assign()
        self.assertEqual([self._reserved(picking) for picking in pickings], [2, 2])
        lines = (pickings[0] | pickings[1]).move_line_ids
        self.assertEqual(len(lines.lot_id), 4)
        self._check_quants(phone)

    def test_proportion_with_channel(self):
        shop_type = self.warehouse.out_type_id.copy({'name': 'Shop', 'sequence_code': 'SHOP'})
        self.warehouse.om_reservation_sharing = 'proportion'
        self._keep(4, picking_type_ids=[Command.set(shop_type.ids)])
        shop = self._delivery(self.anna, 10, picking_type_id=shop_type.id)
        other = self._delivery(self.bert, 10)
        self._receive(14)
        self.assertEqual([self._reserved(shop), self._reserved(other)], [9, 5])

    def test_split(self):
        split = self.env['om.stock.reservation']._split
        self.assertEqual(split([('a', 1, 1), ('b', 1, 1), ('c', 1, 1)], 2, 'proportion'), {'a': 1, 'b': 1, 'c': 0})
        self.assertEqual(split([('a', 5, 1), ('b', 5, 1)], 7, 'first'), {'a': 5, 'b': 2})
        self.assertEqual(split([('a', 5, 1), ('b', 5, 1)], 0, 'proportion'), {'a': 0, 'b': 0})
        shares = split([(n, 7.0, 12.0 if n % 2 else 0.01) for n in range(9)], 20.0, 'proportion')
        self.assertLessEqual(round(sum(shares.values()), 2), 20.0)

    # ------------------------------------------------------------------
    # Moving a reservation
    # ------------------------------------------------------------------

    def _move(self, source, target, quantity, reason='Agreed', user=None):
        source = source.move_ids if source._name == 'stock.picking' else source
        self.env['om.stock.reservation.move'].with_user(user or self.manager)._move(
            source.with_user(user or self.manager), target.move_ids.with_user(user or self.manager), quantity, reason)

    def test_move_reservation(self):
        self._add_stock(self.desk, 10)
        anna, bert = self._waiting(8, 8)
        self._move(anna, bert, 5)
        self.assertEqual([self._reserved(anna), self._reserved(bert)], [3, 7])
        self._check_quants()
        log = self.Log.search([('action', '=', 'move')], limit=1)
        self.assertEqual((log.quantity, log.reason, log.user_id), (5, 'Agreed', self.manager))
        self.assertIn(anna.name, log.source)
        self.assertIn(bert.name, log.target)
        self.assertIn('Agreed', bert.message_ids[0].body)

    def test_move_reservation_refused(self):
        self._add_stock(self.desk, 10)
        anna, bert = self._waiting(8, 8)
        with self.assertRaises(AccessError):
            self._move(anna, bert, 5, user=self.user)
        for quantity in (0, -1, 7, 9):
            with self.assertRaises(UserError):
                self._move(anna, bert, quantity)
        with self.assertRaises(UserError):
            self._move(anna, bert, 5, reason=' ')
        with self.assertRaises(UserError):
            self._move(anna, anna, 1)
        with self.assertRaises(UserError):
            self._move(anna, self._delivery(self.carl, 5, product=self.chair), 1)
        anna.move_ids.picked = True
        with self.assertRaises(UserError):
            self._move(anna, bert, 5)
        anna.button_validate()
        with self.assertRaises(UserError):
            self._move(anna, bert, 5)
        self.assertEqual(self._reserved(bert), 2)

    def test_move_reservation_not_to_a_third(self):
        """ Only the quantity moved, also when more is free or kept back. """
        self._add_stock(self.desk, 10)
        anna = self._delivery(self.anna, 6)
        self._keep(4)
        bert = self._delivery(self.bert, 8)
        self.assertEqual(self._reserved(bert), 0)
        self._move(anna, bert, 5)
        self.assertEqual([self._reserved(anna), self._reserved(bert)], [1, 5])

    def test_move_reservation_unit(self):
        self._add_stock(self.desk, 24)
        anna = self._delivery(self.anna, 2, uom=self.dozen)
        bert = self._delivery(self.bert, 5)
        carl = self._delivery(self.carl, 1, uom=self.dozen)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            self._move(anna, carl, 5)
        self.assertEqual(self._reserved(anna), 24)
        self._move(anna, bert, 5)
        self.assertEqual([self._reserved(anna), self._reserved(bert)], [19, 5])
        self._check_quants()

    def test_move_from_a_hold(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 10)
        bert = self._delivery(self.bert, 4)
        self._move(hold, bert, 4)
        self.assertEqual((hold.quantity_left, self._reserved(bert)), (6, 4))

    def test_move_wizard(self):
        self._add_stock(self.desk, 10)
        anna, bert = self._waiting(8, 8)
        Report = self.env['om.stock.reservation.report'].with_user(self.manager)
        self.env.flush_all()
        line = Report.search([('picking_id', '=', anna.id)])
        self.assertEqual((line.demand, line.reserved, line.missing), (8, 8, 0))
        form = Form.from_action(self.env['om.stock.reservation.report'].with_user(self.manager).env, line.action_move())
        form.target_id = Report.search([('picking_id', '=', bert.id)])
        self.assertEqual(form.quantity, 6)
        form.quantity = 2
        form.reason = 'Agreed'
        form.save().action_confirm()
        self.assertEqual([self._reserved(anna), self._reserved(bert)], [6, 4])

    # ------------------------------------------------------------------
    # Sharing again
    # ------------------------------------------------------------------

    def test_share_again(self):
        self._add_stock(self.desk, 12)
        anna, bert, carl = self._waiting(12, 6, 6)
        self.assertEqual([self._reserved(picking) for picking in (anna, bert, carl)], [12, 0, 0])
        share = self.env['om.stock.reservation.share'].with_user(self.manager).create({
            'product_id': self.desk.id, 'warehouse_id': self.warehouse.id, 'reason': 'Everybody a part'})
        self.assertEqual(share.line_ids.mapped('quantity_new'), [6, 3, 3])
        share.action_confirm()
        self.assertEqual([self._reserved(picking) for picking in (anna, bert, carl)], [6, 3, 3])
        self._check_quants()
        share.action_confirm()
        self.assertEqual(self.Log.search_count([
            ('action', '=', 'share'), ('product_id', '=', self.desk.id)]), 3, "Nothing to do the second time")
        bert.move_ids.picked = True
        with self.assertRaises(UserError):
            share.action_confirm()
        with self.assertRaises(AccessError):
            self.env['om.stock.reservation.share'].with_user(self.user).create({
                'product_id': self.desk.id, 'warehouse_id': self.warehouse.id, 'reason': 'x'})

    def test_share_again_chosen_orders(self):
        self._add_stock(self.desk, 12)
        anna, bert, carl = self._waiting(12, 6, 6)
        with Form(self.env['om.stock.reservation.share'].with_user(self.manager).with_context(
            default_product_id=self.desk.id, default_warehouse_id=self.warehouse.id,
        )) as form:
            form.reason = 'Not Carl'
            with form.line_ids.edit(2) as line:
                line.is_included = False
        form.record.action_confirm()
        self.assertEqual([self._reserved(picking) for picking in (anna, bert, carl)], [8, 4, 0])

    # ------------------------------------------------------------------
    # Quantities entered by hand
    # ------------------------------------------------------------------

    def _by_hand(self, picking, quantity, user):
        """ Validate in the screen, as `user`. """
        picking.move_ids.quantity = quantity
        with patch.object(OmStockReservation, '_can_ask', lambda self: True):
            return picking.with_user(user).button_validate()

    def test_by_hand_warn(self):
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 8)
        bert = self._delivery(self.bert, 5)
        action = self._by_hand(bert, 5, self.user)
        self.assertEqual(action['res_model'], 'om.stock.reservation.check')
        check = self.env[action['res_model']].with_user(self.user).with_context(
            **action['context']).browse(action['res_id'])
        self.assertTrue(check.is_allowed)
        self.assertEqual((check.line_ids.quantity_held, check.line_ids.quantity_kept), (3, 0))
        self.assertIn('Anna', check.line_ids.promised_to)
        with patch.object(OmStockReservation, '_can_ask', lambda self: True):
            check.action_continue()
        self.assertEqual((bert.state, hold.quantity_left), ('done', 5))
        self.assertEqual(self.Log.search([('action', '=', 'by_hand')], limit=1).quantity, 3)

    def test_by_hand_above_the_stock(self):
        """ What was not in stock in the first place was not promised to anybody. """
        self._add_stock(self.desk, 10)
        self._hold(self.anna, 4)
        bert = self._delivery(self.bert, 5)
        action = self._by_hand(bert, 30, self.user)
        self.assertEqual(self.env[action['res_model']].browse(action['res_id']).line_ids.quantity_held, 4)

    def test_by_hand_block(self):
        self.company.om_reservation_hold_policy = 'block'
        self._add_stock(self.desk, 10)
        hold = self._hold(self.anna, 8)
        bert = self._delivery(self.bert, 5)
        action = self._by_hand(bert, 5, self.user)
        check = self.env[action['res_model']].browse(action['res_id']).with_context(**action['context'])
        self.assertFalse(check.is_allowed)
        with patch.object(OmStockReservation, '_can_ask', lambda self: True):
            action = check.with_user(self.user).action_continue()
            self.assertEqual(action['res_model'], 'om.stock.reservation.check')
            self.assertNotEqual(bert.state, 'done')
            # The way out for anybody: only what is free.
            action = check.with_user(self.user).action_leave_promised()
            self.assertEqual(action['res_model'], 'stock.backorder.confirmation')
        self.assertEqual((bert.move_ids.quantity, hold.quantity_left), (2, 8))
        # And for the administrator.
        carl = self._delivery(self.carl, 1)
        action = self._by_hand(carl, 1, self.manager)
        check = self.env[action['res_model']].browse(action['res_id']).with_context(**action['context'])
        self.assertTrue(check.is_allowed)
        with patch.object(OmStockReservation, '_can_ask', lambda self: True):
            check.with_user(self.manager).action_continue()
        self.assertEqual(carl.state, 'done')

    def test_by_hand_kept_back_needs_right(self):
        self._add_stock(self.desk, 10)
        self._keep(8)
        bert = self._delivery(self.bert, 5)
        action = self._by_hand(bert, 5, self.user)
        check = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual((check.is_allowed, check.line_ids.quantity_kept), (False, 3))

    def test_by_hand_not_asked(self):
        """ What the reservation gave never asks, and neither does a script. """
        self._add_stock(self.desk, 10)
        anna = self._delivery(self.anna, 5)
        hold = self._hold(self.bert, 5)
        # Counted less since: the hold is lowered, the reserved delivery goes out without a question.
        self._add_stock(self.desk, -2)
        self.assertIs(self._by_hand(anna, 5, self.user), True)
        self.assertEqual(hold.quantity_left, 3)
        carl = self._delivery(self.carl, 2)
        carl.move_ids.quantity = 2
        carl.button_validate()
        self.assertEqual((carl.state, hold.quantity_left), ('done', 1))

    def test_by_hand_taken_back(self):
        self._add_stock(self.desk, 10)
        self._hold(self.anna, 8)
        bert = self._delivery(self.bert, 5)
        bert.move_ids.quantity = 5
        self.assertEqual(sum(bert.move_line_ids.mapped('om_reservation_over')), 3)
        bert.move_ids.quantity = 2
        self.assertEqual(sum(bert.move_line_ids.mapped('om_reservation_over')), 0)

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------

    def test_screen(self):
        self._add_stock(self.desk, 10)
        self._delivery(self.anna, 3)
        self._hold(self.bert, 2)
        self._keep(1)
        waiting = self._delivery(self.carl, 9)
        self.env.flush_all()
        action = self.desk.product_tmpl_id.with_user(self.user).action_om_reservation_screen()
        screen = self.env[action['res_model']].with_user(self.user).browse(action['res_id'])
        self.assertEqual(
            (screen.quantity_on_hand, screen.quantity_reserved, screen.quantity_held, screen.quantity_kept,
             screen.quantity_free, screen.quantity_missing), (10, 7, 2, 1, 0, 5))
        self.assertEqual(sorted(screen.line_ids.mapped('kind')), ['hold', 'keep', 'move', 'move'])
        self.assertEqual(screen.line_ids.filtered(lambda line: line.picking_id == waiting).reserved, 4)
        hold_line = screen.line_ids.filtered('hold_id')
        hold_line.with_context(om_reservation_screen=True).action_release()
        self.assertEqual(self._reserved(waiting), 6)


@tagged('post_install', '-at_install')
class TestOmStockReservationRequest(ReservationCommon, HttpCase):

    def test_validate_from_a_screen(self):
        """ Only somebody who can answer gets the dialog. """
        self._add_stock(self.desk, 10)
        self._hold(self.anna, 8)
        bert = self._delivery(self.bert, 5)
        bert.move_ids.write({'quantity': 5, 'picked': True})
        self.env.flush_all()
        self.authenticate(self.user.login, self.user.login)
        action = self.make_jsonrpc_request('/web/dataset/call_kw/stock.picking/button_validate', {
            'model': 'stock.picking', 'method': 'button_validate', 'args': [bert.ids],
            'kwargs': {'context': {'allowed_company_ids': self.company.ids}}})
        self.assertEqual(action['res_model'], 'om.stock.reservation.check')
        bert.invalidate_recordset()
        self.assertNotEqual(bert.state, 'done')
