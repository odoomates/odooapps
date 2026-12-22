from odoo import fields
from odoo.tests import tagged

from .common import DAY, DAY_TOTAL, FoodicsCommon, mock_foodics


@tagged('post_install', '-at_install')
class TestFoodicsOrders(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.connect()
        cls.import_menu()

    def test_day_session(self):
        self.import_day()
        Binding = self.env['om.foodics.order']
        bindings = Binding.search([('backend_id', '=', self.backend.id)])
        self.assertEqual(sorted(bindings.mapped('external_id')), ['o-1', 'o-2', 'o-3', 'o-4', 'o-6'])
        session = bindings.record_id.session_id
        self.assertEqual(len(session), 1)
        self.assertEqual(session.state, 'closed')
        self.assertEqual(session.config_id, self.branch().record_id)
        # the session and its entry are on the business day (time zone +03:00)
        self.assertEqual(session.start_at, fields.Datetime.to_datetime('2026-11-30 21:00:00'))
        moves = session.sale_move_ids | session.refund_move_ids
        self.assertEqual(len(moves), 2, "the sales and the refunds")
        self.assertEqual(set(moves.mapped('date')), {fields.Date.to_date(DAY)})
        self.assertEqual(set(moves.mapped('state')), {'posted'})
        for payment in self.env['account.payment'].search([('pos_session_id', '=', session.id)]):
            self.assertEqual(payment.date, fields.Date.to_date(DAY))
        for line in session.bank_statement_line_ids:
            self.assertEqual(line.date, fields.Date.to_date(DAY))
        # the house account payment moved to the customer, on the business day too
        partner = self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-1')
        on_customer = self.env['account.move.line'].search([
            ('partner_id', '=', partner.id), ('account_id', '=', partner.property_account_receivable_id.id)])
        self.assertTrue(on_customer)
        self.assertEqual(set(on_customer.mapped('date')), {fields.Date.to_date(DAY)})
        # totals: every order as paid in Foodics
        o1, o2, o3, o4, o6 = (self.foodics_order(x) for x in ('o-1', 'o-2', 'o-3', 'o-4', 'o-6'))
        self.assertAlmostEqual(o1.amount_total, 49.45)
        self.assertAlmostEqual(o2.amount_total, 15.0)
        self.assertAlmostEqual(o3.amount_total, 30.0, msg="combo 25 and a tip of 5")
        self.assertAlmostEqual(o4.amount_total, -23.0)
        self.assertAlmostEqual(o6.amount_total, 5.75)
        self.assertEqual(o6.partner_id, self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-1'))
        self.assertIn('Foodics 00002', o2.pos_reference)
        self.assertIn('Delivery', o2.general_customer_note)
        self.assertEqual(set(session.order_ids.mapped('state')), {'done'})
        # lines: void fries skipped, cheese a line, the free option in the note, a combo with its items
        self.assertNotIn('Fries', o2.lines.product_id.mapped('name'))
        self.assertIn('No Garlic', o1.lines.filtered(lambda line: line.qty == 2).customer_note or '')
        combo_line = o3.lines.filtered(lambda line: line.product_id.type == 'combo')
        self.assertEqual(len(combo_line.combo_line_ids), 2)
        # the return refunds the line of the sale
        self.assertEqual(o4.lines.refunded_orderline_id.order_id, o1)
        self.assertEqual(o4.refunded_order_id, o1)
        # the dashboard line of the day
        day = self.env['om.foodics.day'].search([('branch_id', '=', self.branch().id)])
        self.assertEqual((day.foodics_count, day.foodics_return_count, day.skipped_count), (4, 1, 1))
        self.assertAlmostEqual(day.foodics_total, DAY_TOTAL)
        self.assertAlmostEqual(day.odoo_total, DAY_TOTAL)
        self.assertEqual(day.state, 'done')
        self.assertEqual(self.branch().last_day, fields.Date.to_date(DAY))

    def test_reimport_idempotent(self):
        self.import_day()
        orders = self.env['pos.order'].search_count([])
        moves = self.env['account.move'].search_count([])
        sessions = self.env['pos.session'].search_count([])
        self.import_day()
        self.assertEqual(self.env['pos.order'].search_count([]), orders)
        self.assertEqual(self.env['account.move'].search_count([]), moves)
        self.assertEqual(self.env['pos.session'].search_count([]), sessions)

    def test_late_order_new_session(self):
        """ An order added in Foodics after the day was imported comes in a second session. """
        sample = self.sample()
        self.import_day(orders=[o for o in sample if o['id'] != 'o-6'])
        first = self.foodics_order('o-1').session_id
        self.import_day(orders=sample)
        late = self.foodics_order('o-6')
        self.assertTrue(late)
        self.assertNotEqual(late.session_id, first)
        self.assertEqual(late.session_id.state, 'closed')
        self.assertEqual(self.env['pos.order'].search_count([('session_id', '=', first.id)]), 4)

    def test_till_sessions(self):
        self.backend.session_mode = 'till'
        self.import_day()
        Session = self.env['om.foodics.session']
        sessions = Session.search([('backend_id', '=', self.backend.id)])
        self.assertEqual(sorted(sessions.mapped('external_id')), sorted(['till:till-1', 'till:till-2',
                                                                         f'day:br-1:{DAY}']))
        till1 = sessions.filtered(lambda s: s.external_id == 'till:till-1').record_id
        till2 = sessions.filtered(lambda s: s.external_id == 'till:till-2').record_id
        # o-1 on device 1, o-2 in till 1 only; o-3 and o-4 on device 2; o-6 in both tills: the day session
        self.assertEqual(self.foodics_order('o-1').session_id, till1)
        self.assertEqual(self.foodics_order('o-2').session_id, till1)
        self.assertEqual(self.foodics_order('o-3').session_id, till2)
        self.assertEqual(self.foodics_order('o-4').session_id, till2)
        self.assertNotIn(self.foodics_order('o-6').session_id, till1 | till2)
        self.assertEqual(till1.start_at, fields.Datetime.to_datetime('2026-12-01 05:00:00'))
        self.assertEqual(set(sessions.record_id.mapped('state')), {'closed'})
        moves = sessions.record_id.sale_move_ids | sessions.record_id.refund_move_ids
        self.assertEqual(set(moves.mapped('date')), {fields.Date.to_date(DAY)})

    def test_till_open_waits(self):
        self.backend.session_mode = 'till'
        tills = [dict(t) for t in self.routes()['GET tills']['data']]
        tills[1]['closed_at'] = None
        result, _fake = self.import_day(tills=tills)
        self.assertIn('still open', result)
        self.assertFalse(self.env['om.foodics.order'].search([('backend_id', '=', self.backend.id)]))
        # the final catch-up of a switch does not wait
        self.import_day(tills=tills, final=True)
        self.assertTrue(self.foodics_order('o-3'))

    def test_adjustment_and_mismatch(self):
        """ Foodics rounding makes the paid total 1 cent above the lines: an adjustment line. """
        sample = self.sample()
        o1 = sample[0]
        o1['total_price'] = 49.46
        o1['payments'][0]['amount'] = 49.46
        self.import_day(orders=[o1])
        order = self.foodics_order('o-1')
        self.assertAlmostEqual(order.amount_total, 49.46)
        adjustment = order.lines.filtered(lambda line: line.product_id == self.backend.adjustment_product_id)
        self.assertAlmostEqual(adjustment.price_subtotal_incl, 0.01)
        self.assertFalse(adjustment.tax_ids)

    def test_unpaid_order_skipped(self):
        sample = self.sample()
        o1 = sample[0]
        o1['payments'] = []
        o6 = next(o for o in sample if o['id'] == 'o-6')
        o6['customer'] = None
        self.import_day(orders=[o1, o6])
        self.assertFalse(self.foodics_order('o-1'))
        self.assertFalse(self.foodics_order('o-6'), "paid on a customer account without a customer")
        mismatch = self.env['om.connector.mismatch'].search([('backend_model', '=', 'om.foodics.backend'),
                                                             ('kind', '=', 'total')])
        self.assertIn('00001', ' '.join(mismatch.mapped('message')))
        self.assertIn('00006', ' '.join(mismatch.mapped('message')))

    def test_whole_return(self):
        """ A sale imported on its day, returned as a whole later: a refund of the sale; a sale returned
        the same day before any import: nothing. """
        sample = self.sample()
        self.import_day(orders=[sample[0]])
        sale = self.foodics_order('o-1')
        returned = dict(sample[0], status=5)
        cancelled = dict(sample[1], status=5)
        self.import_day(orders=[returned, cancelled])
        refund = self.env['om.foodics.order'].search([('external_id', '=', 'o-1:return')]).record_id
        self.assertAlmostEqual(refund.amount_total, -49.45)
        self.assertEqual(refund.refunded_order_id, sale)
        self.assertFalse(self.env['om.foodics.order'].search([('external_id', 'like', 'o-2')]), "nothing came")

    def test_summary(self):
        self.import_day(summary=True)
        bindings = self.env['om.foodics.order'].search([('backend_id', '=', self.backend.id)])
        self.assertEqual(len(bindings), 5)
        summary = bindings.filtered(lambda b: b.kind == 'summary').record_id
        self.assertEqual(len(summary), 1)
        self.assertAlmostEqual(summary.amount_total, DAY_TOTAL - 5.75 + 5, msg="with the tip")
        # paid on the house account: one by one, on the customer
        house = self.foodics_order('o-6')
        self.assertNotEqual(house, summary)
        self.assertTrue(house.partner_id)
        self.assertEqual(house.session_id, summary.session_id)
        order = summary
        self.assertEqual(order.session_id.state, 'closed')
        self.assertEqual(set(order.session_id.sale_move_ids.mapped('date')), {fields.Date.to_date(DAY)})
        day = self.env['om.foodics.day'].search([('branch_id', '=', self.branch().id)])
        self.assertEqual(day.state, 'done')
        self.import_day(summary=True)
        self.assertEqual(self.env['om.foodics.order'].search_count([('backend_id', '=', self.backend.id)]), 5)

    def test_schedule_and_job(self):
        """ The daily sync queues the closed days of each branch once; the job imports the day. """
        self.branch('br-2').import_orders = False
        self.backend.start_date = fields.Date.to_date(DAY)
        with mock_foodics(self.routes()) as fake:
            jobs = self.backend._fdk_schedule_orders()
            again = self.backend._fdk_schedule_orders()
            self.assertEqual(jobs, again, "one job per branch and day")
            self.assertGreaterEqual(len(jobs), 1)
            job = jobs.filtered(lambda j: j.payload['date'] == DAY)
            job.sudo()._run()
        self.assertEqual(job.state, 'done', job.error)
        self.assertIn('GET orders', fake.paths())
        self.assertTrue(self.foodics_order('o-1'))
        self.assertIn('o-1', job.received_html or '', "the orders received are kept on the job")

    def test_day_not_closed_waits(self):
        backend = self.backend
        today = backend._fdk_today()
        routes = self.routes()
        routes['GET branch_business_days'] = {'data': [{'id': 'bd-1', 'closed_at': None}], 'meta': {'last_page': 1}}
        with mock_foodics(routes):
            self.assertFalse(backend._fdk_day_closed(self.branch(), today, today))
        routes['GET branch_business_days'] = {'data': [{'id': 'bd-1', 'closed_at': '2026-12-02 01:00:00'}],
                                              'meta': {'last_page': 1}}
        with mock_foodics(routes):
            self.assertTrue(backend._fdk_day_closed(self.branch(), today, today))

    def test_closing_without_context_unchanged(self):
        """ A session closed by a cashier (no Foodics context) keeps today's date. """
        self.import_day(orders=[])
        config = self.branch().record_id
        session = self.env['pos.session'].create({'config_id': config.id, 'user_id': self.env.user.id})
        session.set_opening_control(0, '')
        cash = self.branch().cash_method_id
        cola = self.env['om.foodics.product']._fdk_record(self.backend, 'p-cola')
        order = self.env['pos.order'].create({
            'session_id': session.id, 'amount_tax': 0, 'amount_total': 5.75, 'amount_paid': 0, 'amount_return': 0,
            'lines': [fields.Command.create({'product_id': cola.id, 'qty': 1, 'price_unit': 5.75,
                                             'price_subtotal': 5.0, 'price_subtotal_incl': 5.75,
                                             'tax_ids': [fields.Command.set(cola.taxes_id.ids)]})]})
        order.add_payment({'pos_order_id': order.id, 'amount': 5.75, 'payment_method_id': cash.id})
        order.action_pos_order_paid()
        session.close_session_from_ui({cash.id: session.bank_statement_id.balance_end + 5.75})
        self.assertEqual(session.state, 'closed')
        self.assertTrue(session.sale_move_ids)
        self.assertEqual(session.sale_move_ids.date, fields.Date.context_today(session))
        self.assertTrue(session.bank_statement_line_ids)
        self.assertEqual(set(session.bank_statement_line_ids.mapped('date')), {fields.Date.context_today(session)})
