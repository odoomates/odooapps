import copy

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from odoo.addons.om_foodics.tests.common import CUSTOMERS, DAY, FoodicsCommon, mock_foodics, page

LOYALTY_SETTINGS = {
    'loyalty_enabled': True, 'loyalty_method': 'points', 'loyalty_minimum_order_price': 10,
    'loyalty_reward_required_points': 100, 'loyalty_reward_type': 1, 'loyalty_reward_value': 10,
    'loyalty_reward_maximum_amount': 30, 'loyalty_reward_validity_in_days': 365,
}
REWARDS = [
    {'id': 'lr-1', 'customer': {'id': 'cu-1'}, 'order': None, 'type': 1, 'valid_to': '2099-01-04', 'amount': 15,
     'maximum_discount_amount': 20, 'code': 'MOW4V4'},
    {'id': 'lr-2', 'customer': {'id': 'cu-1'}, 'order': {'id': 'o-1'}, 'type': 1, 'valid_to': '2099-01-04',
     'amount': 15, 'maximum_discount_amount': 20, 'code': 'USED01'},
    {'id': 'lr-3', 'customer': {'id': 'cu-1'}, 'order': None, 'type': 1, 'valid_to': '2020-01-04', 'amount': 15,
     'maximum_discount_amount': 20, 'code': 'OLD001'},
    {'id': 'lr-4', 'customer': {'id': 'cu-2'}, 'order': None, 'type': 2, 'valid_to': '2099-03-01', 'amount': 5,
     'maximum_discount_amount': 0, 'code': 'AMT005'},
]
GIFT_CARD_TRANSACTIONS = [
    {'id': 'gt-1', 'amount': -59.5, 'old_balance': 100, 'new_balance': 40.5, 'order': {'id': 'o-9'},
     'gift_card': {'id': 'gc-1', 'amount': 100, 'balance': 40.5, 'code': 'GC100'},
     'created_at': '2026-11-20 10:00:00', 'updated_at': '2026-11-20 10:00:00'},
    {'id': 'gt-2', 'amount': -20, 'old_balance': 50, 'new_balance': 30, 'order': {'id': 'o-8'},
     'gift_card': {'id': 'gc-2', 'amount': 50, 'balance': 30, 'code': 'GC050'},
     'created_at': '2026-11-21 10:00:00', 'updated_at': '2026-11-21 10:00:00'},
]
LOYALTY_TRANSACTIONS = [
    {'id': 'lt-1', 'customer': {'id': 'cu-1'}, 'order': {'id': 'o-7'}, 'amount': 70, 'is_redeemed': False,
     'created_at': '2026-11-20 09:00:00', 'updated_at': '2026-11-20 09:00:00'},
    {'id': 'lt-2', 'customer': {'id': 'cu-1'}, 'order': {'id': 'o-6'}, 'amount': 50, 'is_redeemed': False,
     'created_at': '2026-11-22 09:00:00', 'updated_at': '2026-11-22 09:00:00'},
]


def loyalty_customers(balances=None):
    customers = copy.deepcopy(CUSTOMERS)
    for customer in customers:
        customer['loyalty_balance'] = (balances or {'cu-1': 120.0}).get(customer['id'], 0)
    return customers


@tagged('post_install', '-at_install')
class TestFoodicsLoyalty(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.connect()
        cls.import_menu()

    @classmethod
    def routes(cls, balances=None, rewards=None, transactions=None, gift_transactions=None, **kwargs):
        routes = super().routes(**kwargs)
        routes['GET settings']['data'] = {**routes['GET settings']['data'], **LOYALTY_SETTINGS}
        routes['GET customers'] = page(loyalty_customers(balances))
        for customer in loyalty_customers(balances):
            routes[f"GET customers/{customer['id']}"] = {'data': customer}
        routes['GET loyalty_rewards'] = page(REWARDS if rewards is None else rewards)
        routes['GET loyalty_transactions'] = page(LOYALTY_TRANSACTIONS if transactions is None else transactions)
        gift_transactions = GIFT_CARD_TRANSACTIONS if gift_transactions is None else gift_transactions

        def gift_card_transactions(params, _json):
            card = params.get('filter[gift_card_id]')
            return page([t for t in gift_transactions if not card or t['gift_card']['id'] == card])
        routes['GET gift_card_transactions'] = gift_card_transactions
        return routes

    def import_loyalty(self, routes=None):
        with mock_foodics(routes or self.routes()):
            return self.backend._fdk_import_loyalty()

    def card(self, key):
        return self.env['om.foodics.loyalty.card']._fdk_record(self.backend, key)

    def test_points_rewards_gift_cards(self):
        mails = self.env['mail.mail'].search_count([])
        result = self.import_loyalty()
        self.assertEqual(result, 'points: 1, rewards: 2, gift cards: 2')
        self.assertEqual(self.env['mail.mail'].search_count([]), mails, "no mail to the customers")
        sara = self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-1')
        omar = self.env['om.foodics.customer']._fdk_record(self.backend, 'cu-2')
        # loyalty points: the program of the Foodics settings
        points = self.card('points:cu-1')
        self.assertEqual((points.partner_id, points.points), (sara, 120.0))
        self.assertFalse(self.card('points:cu-2'), "no points, no card")
        program = points.program_id
        self.assertEqual(program.program_type, 'loyalty')
        self.assertEqual(program.company_id, self.company)
        self.assertEqual(program.pos_config_ids, self.backend.branch_ids.record_id)
        self.assertEqual((program.rule_ids.reward_point_mode, program.rule_ids.minimum_amount), ('money', 10))
        self.assertEqual((program.reward_ids.discount_mode, program.reward_ids.discount,
                          program.reward_ids.required_points, program.reward_ids.discount_max_amount),
                         ('percent', 10, 100, 30))
        self.assertFalse(program.communication_plan_ids)
        self.assertEqual(points.history_ids.issued, 120.0)
        # rewards: the unused ones only, as coupons with their code and last day
        coupon = self.card('reward:lr-1')
        self.assertEqual((coupon.code, coupon.partner_id, coupon.points, str(coupon.expiration_date)),
                         ('MOW4V4', sara, 1.0, '2099-01-04'))
        self.assertEqual(coupon.program_id.program_type, 'coupons')
        self.assertEqual((coupon.program_id.reward_ids.discount, coupon.program_id.reward_ids.discount_max_amount),
                         (15, 20))
        self.assertFalse(self.card('reward:lr-2'), "used")
        self.assertFalse(self.card('reward:lr-3'), "expired")
        amount = self.card('reward:lr-4')
        self.assertEqual((amount.partner_id, amount.program_id.reward_ids.discount_mode), (omar, 'per_order'))
        self.assertNotEqual(amount.program_id, coupon.program_id)
        # gift cards with their balance
        gift = self.card('gift_card:gc-1')
        self.assertEqual((gift.code, gift.points, gift.program_id.program_type), ('GC100', 40.5, 'gift_card'))
        self.assertEqual(self.card('gift_card:gc-2').program_id, gift.program_id)

    def use_in_odoo(self, card, change):
        """ What the point of sale does with a card: its points change, with a line of its history. """
        card.points += change
        self.env['loyalty.history'].create({'card_id': card.id, 'description': 'POS order', 'issued': max(change, 0),
                                            'used': max(-change, 0)})

    def mismatches(self, reference):
        return self.env['om.connector.mismatch'].search([('backend_id', '=', self.backend.id),
                                                         ('reference', '=', reference)])

    def test_transactions_applied_once(self):
        self.import_loyalty()
        points, gift = self.card('points:cu-1'), self.card('gift_card:gc-1')
        self.assertEqual((points.points, gift.points), (120.0, 40.5), "the first import counts the transactions")
        self.use_in_odoo(points, -30)
        self.use_in_odoo(gift, -0.5)
        transactions = copy.deepcopy(LOYALTY_TRANSACTIONS) + [
            {'id': 'lt-3', 'customer': {'id': 'cu-1'}, 'amount': 25.5, 'is_redeemed': False,
             'created_at': '2026-12-01 09:00:00', 'updated_at': '2026-12-01 09:00:00'}]
        transactions[0]['amount'] = 40  # a return of the order: 30 points less
        gifts = copy.deepcopy(GIFT_CARD_TRANSACTIONS) + [
            {'id': 'gt-3', 'amount': -10.5, 'old_balance': 40.5, 'new_balance': 30,
             'gift_card': {'id': 'gc-1', 'amount': 100, 'balance': 30, 'code': 'GC100'},
             'created_at': '2026-12-01 10:00:00', 'updated_at': '2026-12-01 10:00:00'}]
        rewards = copy.deepcopy(REWARDS)
        rewards[0]['order'] = {'id': 'o-2'}
        routes = self.routes(balances={'cu-1': 115.5}, rewards=rewards, transactions=transactions,
                             gift_transactions=gifts)
        for _again in range(2):
            self.import_loyalty(routes)
            # Foodics 120 - 30 + 25.5, and the 30 used in Odoo kept
            self.assertEqual(points.points, 85.5)
            self.assertEqual(gift.points, 29.5)
            self.assertEqual(self.card('reward:lr-1').points, 0.0, "used since in Foodics")
            self.assertEqual(sorted(points.history_ids.mapped(lambda h: h.issued - h.used)), [-30, -30, 25.5, 120])
            self.assertEqual(sorted(gift.history_ids.mapped(lambda h: h.issued - h.used)), [-10.5, -0.5, 40.5])
        self.assertFalse(self.mismatches(points.code) | self.mismatches('GC100'))
        binding = self.env['om.foodics.loyalty.card']._connector_find(self.backend, 'points:cu-1')
        self.assertEqual((binding.balance, binding.odoo_use), (115.5, -30))
        # redeemed in Foodics: its points leave the card
        transactions[1]['is_redeemed'] = True
        self.import_loyalty(self.routes(balances={'cu-1': 65.5}, rewards=rewards, transactions=transactions,
                                        gift_transactions=gifts))
        self.assertEqual(points.points, 35.5)
        self.assertFalse(self.mismatches(points.code))

    def test_difference_noted_not_overwritten(self):
        self.import_loyalty()
        points = self.card('points:cu-1')
        self.import_loyalty(self.routes(balances={'cu-1': 200.0}))
        self.assertEqual(points.points, 120.0, "the balance is not overwritten")
        mismatch = self.mismatches(points.code)
        self.assertEqual(len(mismatch), 1)
        self.assertIn('200', mismatch.message)
        self.import_loyalty(self.routes(balances={'cu-1': 200.0}))
        self.assertEqual(len(self.mismatches(points.code)), 1, "noted once")
        # the reset from Foodics: every card to its Foodics balance
        self.use_in_odoo(self.card('gift_card:gc-1'), -0.5)
        self.backend._fdk_reset_loyalty_balances()
        self.assertEqual(points.points, 200.0)
        self.assertEqual(self.card('gift_card:gc-1').points, 40.5)
        self.assertIn('Reset from Foodics', points.history_ids.mapped('description'))
        self.assertEqual(self.card('reward:lr-1').points, 1.0, "the coupons are not reset")
        self.import_loyalty(self.routes(balances={'cu-1': 200.0}))
        self.assertEqual(points.points, 200.0)
        self.assertEqual(len(self.mismatches(points.code)), 1)

    def test_reset_for_managers_only(self):
        self.import_loyalty()
        user = self.env['res.users'].create({
            'name': 'Connector User', 'login': 'fdk_loyalty_user', 'company_id': self.company.id,
            'company_ids': [(6, 0, self.company.ids)],
            'group_ids': [(6, 0, [self.env.ref('om_connector_base.group_om_connector_user').id,
                                  self.env.ref('base.group_user').id])]})
        with self.assertRaises(AccessError):
            self.backend.with_user(user).action_reset_loyalty_balances()
        self.backend.action_reset_loyalty_balances()
        jobs = self.env['om.connector.job'].search(self.backend._connector_job_domain())
        self.assertIn('_connector_job_reset_loyalty', jobs.mapped('method_name'))

    def test_coupon_used_in_odoo_stays_used(self):
        self.import_loyalty()
        coupon = self.card('reward:lr-1')
        self.use_in_odoo(coupon, -1)
        self.import_loyalty()
        self.assertEqual(coupon.points, 0.0)

    def test_transactions_not_allowed(self):
        routes = self.routes()
        routes['GET loyalty_transactions'] = (403, {'message': 'This action is unauthorized.'})
        self.import_loyalty(routes)
        points = self.card('points:cu-1')
        self.assertEqual(points.points, 120.0)
        routes = self.routes(balances={'cu-1': 95.5})
        routes['GET loyalty_transactions'] = (403, {'message': 'This action is unauthorized.'})
        self.import_loyalty(routes)
        self.assertEqual(points.points, 95.5, "never used in Odoo: the Foodics balance")
        self.use_in_odoo(points, -10)
        routes = self.routes(balances={'cu-1': 80.0})
        routes['GET loyalty_transactions'] = (403, {'message': 'This action is unauthorized.'})
        self.import_loyalty(routes)
        self.assertEqual(points.points, 85.5, "used in Odoo: not changed")
        self.assertTrue(self.mismatches(points.code))

    def test_code_of_another_card(self):
        other = self.env['loyalty.program'].create({'name': 'Odoo coupons', 'program_type': 'coupons'})
        self.env['loyalty.card'].create({'program_id': other.id, 'code': 'GC100', 'points': 1})
        self.import_loyalty()
        self.assertFalse(self.card('gift_card:gc-1'))
        self.assertTrue(self.env['om.connector.mismatch'].search([('reference', '=', 'GC100')]))

    def test_part_not_allowed(self):
        routes = self.routes()
        routes['GET loyalty_rewards'] = (403, {'message': 'This action is unauthorized.'})
        result = self.import_loyalty(routes)
        self.assertEqual(result, 'points: 1, rewards: not allowed by Foodics, gift cards: 2')

    def test_gift_card_sold_with_an_order(self):
        self.import_loyalty()
        orders = self.sample()
        orders[1]['gift_card'] = {'id': 'gc-9', 'amount': 200, 'balance': 180, 'code': 'GC200'}
        # used before the order is imported: in the balance read with the order
        gifts = copy.deepcopy(GIFT_CARD_TRANSACTIONS) + [
            {'id': 'gt-9', 'amount': -20, 'old_balance': 200, 'new_balance': 180,
             'gift_card': {'id': 'gc-9', 'amount': 200, 'balance': 180, 'code': 'GC200'},
             'created_at': '2026-12-01 21:00:00', 'updated_at': '2026-12-01 21:00:00'}]
        with mock_foodics(self.routes(orders=orders, gift_transactions=gifts)) as fake:
            self.backend._fdk_import_day(self.branch(), fields.Date.to_date(DAY))
        self.assertIn('gift_card', next(c[2] for c in fake.calls if c[1] == 'orders')['include'].split(','))
        card = self.card('gift_card:gc-9')
        self.assertEqual((card.code, card.points), ('GC200', 180.0))
        self.assertEqual(card.partner_id, self.foodics_order('o-2').partner_id)
        self.import_loyalty(self.routes(gift_transactions=gifts))
        self.assertEqual(card.points, 180.0, "the use before the import is not taken twice")

    def test_switch_people_queues_the_loyalty(self):
        self.backend.mode = 'switch'
        self.backend.action_switch_people()
        jobs = self.env['om.connector.job'].search(self.backend._connector_job_domain())
        self.assertIn('_connector_job_import_loyalty', jobs.mapped('method_name'))


@tagged('post_install', '-at_install')
class TestFoodicsLoyaltyUninstall(TransactionCase):

    def test_no_field_on_standard_models(self):
        fields_of_app = self.env['ir.model.data'].search([
            ('module', '=', 'om_foodics_loyalty'), ('model', '=', 'ir.model.fields')]).mapped('res_id')
        # each module that extends a model also owns its id and display_name fields
        fields_ = self.env['ir.model.fields'].browse(fields_of_app).filtered(
            lambda f: f.name not in ('id', 'display_name'))
        self.assertFalse(fields_.filtered(lambda f: not f.model.startswith('om.foodics.')))
