from datetime import timedelta

from odoo import Command, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare, float_is_zero

from odoo.addons.om_foodics.tools import FoodicsAuthError

# Foodics discount types of the loyalty rewards
REWARD_PERCENT = 1
# the balances are compared to the cent
PRECISION = 2
# the transactions read again before the last one seen (a transaction read twice is applied once)
OVERLAP = timedelta(days=1)
MANAGER_GROUP = 'om_connector_base.group_om_connector_manager'


def _amount(value):
    """ A Foodics number; booleans and text are not amounts. """
    if isinstance(value, bool):
        return 0.0
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


class OmFoodicsLoyaltyProgram(models.Model):
    """ An Odoo loyalty program made for Foodics: the loyalty points, the gift cards, or the coupons of
    one kind of Foodics loyalty reward. """
    _name = 'om.foodics.loyalty.program'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Loyalty Program'

    record_id = fields.Many2one('loyalty.program', string='Program', ondelete='cascade', index=True)
    kind = fields.Selection([('points', 'Loyalty Points'), ('gift_card', 'Gift Cards'), ('reward', 'Rewards')],
                            required=True, readonly=True)


class OmFoodicsLoyaltyCard(models.Model):
    """ A Foodics loyalty balance, loyalty reward or gift card, and its Odoo card or coupon. Its balance comes
    from Foodics once, when the card is made; then the Foodics transactions are added to it, so that what the
    card earns or spends in Odoo stays. """
    _name = 'om.foodics.loyalty.card'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Loyalty Card'

    record_id = fields.Many2one('loyalty.card', string='Card', ondelete='cascade', index=True)
    kind = fields.Selection([('points', 'Loyalty Points'), ('gift_card', 'Gift Card'), ('reward', 'Reward')],
                            required=True, readonly=True)
    balance = fields.Float(readonly=True, digits=(16, 4),
                           help="The points, or the amount left on the gift card, in Foodics.")
    points = fields.Float(related='record_id.points', string='Balance in Odoo')
    synced_points = fields.Float(string='Balance After the Import', readonly=True, digits=(16, 4),
                                 help="The balance of the Odoo card when the import last changed it.")
    odoo_use = fields.Float(string='Change in Odoo', readonly=True, digits=(16, 4),
                            help="What the card earned (+) or spent (-) in Odoo, in the point of sale or by hand, "
                                 "since its balance last came from Foodics.")
    partner_id = fields.Many2one(related='record_id.partner_id', string='Customer')

    def _fdk_report_value(self):
        return self.balance

    def _fdk_note_odoo_use(self):
        """ Add to ``odoo_use`` what the card changed in Odoo since the import last wrote it. """
        for binding in self.filtered('record_id'):
            change = binding.record_id.points - binding.synced_points
            if not float_is_zero(change, precision_digits=4):
                binding.write({'odoo_use': binding.odoo_use + change, 'synced_points': binding.record_id.points})


class OmFoodicsLoyaltyTransaction(models.Model):
    """ A Foodics loyalty or gift card transaction, and the points of it already in the Odoo card: in its
    balance when the card was made, or added since by a line of its history. """
    _name = 'om.foodics.loyalty.transaction'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics Loyalty Transaction'

    record_id = fields.Many2one('loyalty.history', string='History Line', ondelete='set null',
                                index='btree_not_null')
    kind = fields.Selection([('points', 'Loyalty Points'), ('gift_card', 'Gift Card')], required=True,
                            readonly=True)
    card_key = fields.Char(string='Foodics Card', readonly=True, index=True)
    points = fields.Float(readonly=True, digits=(16, 4),
                          help="The points (or amount) of the transaction counted in the Odoo card.")


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    last_loyalty_import = fields.Datetime(string='Loyalty Imported On', readonly=True, copy=False)
    loyalty_transactions_after = fields.Datetime(readonly=True, copy=False,
                                                 help="The last loyalty transaction read from Foodics.")
    gift_card_transactions_after = fields.Datetime(readonly=True, copy=False,
                                                   help="The last gift card transaction read from Foodics.")
    loyalty_card_count = fields.Integer(compute='_compute_loyalty_card_count')

    def _compute_loyalty_card_count(self):
        counts = {backend.id: count for backend, count in self.env['om.foodics.loyalty.card']._read_group(
            [('backend_id', 'in', self.ids)], ['backend_id'], ['__count'])}
        for backend in self:
            backend.loyalty_card_count = counts.get(backend.id, 0)

    def action_open_loyalty_cards(self):
        return self._fdk_action('om.foodics.loyalty.card', self.env._("Loyalty and Gift Cards"), 'list')

    # ------------------------------------------------------------------
    # Operations, schedule, switch step and report
    # ------------------------------------------------------------------

    def _connector_operations(self):
        return super()._connector_operations() + [
            {'key': 'loyalty', 'label': self.env._("Import the loyalty and gift cards"),
             'help': self.env._("Loyalty points of the customers, unused loyalty rewards and gift card "
                                "balances.")},
        ]

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        if key == 'loyalty':
            self.ensure_one()
            self._fdk_check_active()
            return self._fdk_enqueue_loyalty()
        return super()._connector_run_operation(key, date_from=date_from, date_to=date_to, by=by)

    def _fdk_enqueue_loyalty(self):
        return self._connector_enqueue_once('_connector_job_import_loyalty',
                                            name=self.env._("Import the loyalty and gift cards"))

    def action_import_loyalty(self):
        self._fdk_check_active()
        for backend in self:
            backend._fdk_enqueue_loyalty()
        return self._fdk_notify(self.env._("The loyalty and gift card import is queued."))

    def action_reset_loyalty_balances(self):
        """ Queue an import of the loyalty and gift cards, then set every card to its Foodics balance. """
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(self.env._("Only the connector managers may reset the balances from Foodics."))
        self._fdk_check_active()
        for backend in self:
            backend._connector_enqueue_once('_connector_job_reset_loyalty',
                                            name=self.env._("Reset the loyalty and gift card balances"))
        return self._fdk_notify(self.env._("The reset of the balances from Foodics is queued."))

    def _fdk_schedule_master(self):
        jobs = super()._fdk_schedule_master()
        for backend in self.filtered(lambda b: b.mode != 'switched' and b.state == 'connected'):
            jobs |= backend._fdk_enqueue_loyalty()
        return jobs

    def action_switch_people(self):
        result = super().action_switch_people()
        for backend in self:
            backend._fdk_enqueue_loyalty()
        return result

    def _fdk_report_models(self):
        return super()._fdk_report_models() + ['om.foodics.loyalty.program', 'om.foodics.loyalty.card']

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------

    def _connector_job_import_loyalty(self, job):
        return job.backend._fdk_import_loyalty()

    def _connector_job_reset_loyalty(self, job):
        result = job.backend._fdk_import_loyalty()
        return f'{result}; {job.backend._fdk_reset_loyalty_balances()}'

    def _fdk_import_loyalty(self):
        """ The loyalty points, the unused loyalty rewards and the gift cards. A part Foodics does not give
        (a scope the app lacks) is skipped and named in the result. """
        self.ensure_one()
        self._fdk_check_active()
        client = self._fdk_client()
        results = []
        for label, method in ((self.env._("points"), self._fdk_import_loyalty_points),
                              (self.env._("rewards"), self._fdk_import_loyalty_rewards),
                              (self.env._("gift cards"), self._fdk_import_gift_cards)):
            try:
                count = method(client)
            except FoodicsAuthError:
                results.append(self.env._("%(part)s: not allowed by Foodics", part=label))
                continue
            results.append(self.env._("%(part)s: %(count)s", part=label, count=count))
        self.with_context(om_foodics_switching=True).last_loyalty_import = fields.Datetime.now()
        return ', '.join(results)

    def _fdk_import_loyalty_points(self, client):
        """ A loyalty card per customer with points (``loyalty_balance``, read with the customers), then the
        loyalty transactions since the last import added to the cards. """
        settings = None
        balances, opened = {}, set()
        Card = self.env['om.foodics.loyalty.card']
        for data in client.list('customers', {'include': 'addresses'}):
            if data.get('deleted_at') or data.get('loyalty_balance') is None:
                continue
            key = f"points:{data['id']}"
            balance = _amount(data['loyalty_balance'])
            if not Card._connector_find(self, key):
                if not balance:
                    continue
                if settings is None:
                    settings = client.get('settings') or {}
                partner = self._fdk_customer(data)
                if not self._fdk_open_card(key, 'points', self._fdk_points_program(settings), partner, balance):
                    continue
                opened.add(key)
            balances[key] = balance
        punches = None
        try:
            first = not self.loyalty_transactions_after
            items = self._fdk_transactions(client, 'loyalty_transactions', 'loyalty_transactions_after')
            for data in items:
                if punches is None:
                    punches = (settings if settings is not None else client.get('settings') or {}).get(
                        'loyalty_method') == 'punches'
                customer = (data.get('customer') or {}).get('id')
                points = 0.0 if data.get('is_redeemed') else (1.0 if punches else _amount(data.get('amount')))
                if customer:
                    self._fdk_apply_transaction('points', data, f'points:{customer}', points, opened, first)
        except FoodicsAuthError:
            self._fdk_set_unused_cards(balances, opened)
        self._fdk_check_balances(balances)
        return len(balances)

    def _fdk_import_loyalty_rewards(self, client):
        """ A coupon per loyalty reward not used and not expired: its code, customer and last day. A reward
        used in Foodics since its import has no point left; a coupon used in Odoo stays used. """
        today = self._fdk_today()
        count = 0
        Card = self.env['om.foodics.loyalty.card']
        for data in client.list('loyalty_rewards'):
            key = f"reward:{data['id']}"
            used = bool((data.get('order') or {}).get('id'))
            valid_to = fields.Date.to_date(str(data['valid_to'])[:10]) if data.get('valid_to') else False
            binding = Card._connector_find(self, key)
            if binding:
                self._fdk_update_reward(binding, used, valid_to)
                count += 1
                continue
            if used or (valid_to and valid_to < today):
                continue
            partner = self._fdk_customer(data.get('customer')) if (data.get('customer') or {}).get('id') \
                else self.env['res.partner']
            program = self._fdk_reward_program(data.get('type'), data.get('amount'),
                                               data.get('maximum_discount_amount'))
            if self._fdk_open_card(key, 'reward', program, partner, 1.0, code=data.get('code'),
                                   expiration=valid_to):
                count += 1
        return count

    def _fdk_update_reward(self, binding, used, valid_to):
        """ A reward used in Foodics: its coupon to 0. Never back to 1: a coupon used in Odoo stays used. """
        card = binding.record_id.sudo().with_context(loyalty_no_mail=True)
        if not card:
            return
        if used and float_compare(card.points, 0.0, precision_digits=4) > 0:
            self._fdk_change_card(binding, -card.points, self.env._("Reward used in Foodics"))
        if valid_to and card.expiration_date != valid_to:
            card.expiration_date = valid_to
        binding.write({'balance': 0.0 if used else 1.0, 'sync_date': fields.Datetime.now()})

    def _fdk_import_gift_cards(self, client):
        """ The gift cards used since the last import (Foodics lists no gift cards, only their transactions):
        made with their balance, or the transactions added to them. The gift cards sold come with the
        orders. """
        balances, opened = {}, set()
        Card = self.env['om.foodics.loyalty.card']
        transactions = []
        first = not self.gift_card_transactions_after
        for data in self._fdk_transactions(client, 'gift_card_transactions', 'gift_card_transactions_after',
                                           {'include': 'gift_card'}):
            card = data.get('gift_card') or {}
            if not card.get('id'):
                continue
            key = f"gift_card:{card['id']}"
            if not Card._connector_find(self, key) and key not in opened and card.get('code'):
                if not self._fdk_gift_card(card):
                    continue
                opened.add(key)
            if 'balance' in card:
                balances[key] = self.currency_id.round(_amount(card['balance']))
            transactions.append((data, key))
        for data, key in transactions:
            self._fdk_apply_transaction('gift_card', data, key, self.currency_id.round(_amount(data.get('amount'))),
                                        opened, first)
        self._fdk_check_balances(balances)
        return len(balances)

    def _fdk_transactions(self, client, path, cursor_field, params=None):
        """ The transactions of ``path`` changed since the last import (a day more: a transaction read twice
        is applied once); the last one read is kept for the next import. """
        after = self[cursor_field]
        query = dict(params or {})
        if after:
            query['filter[updated_after]'] = fields.Date.to_string((after - OVERLAP).date())
        items = list(client.list(path, query))
        last = max((fields.Datetime.to_datetime(str(item.get('updated_at') or item.get('created_at'))[:19])
                    for item in items if item.get('updated_at') or item.get('created_at')),
                   default=None if after else fields.Datetime.now())
        if last and (not after or last > after):
            self.with_context(om_foodics_switching=True)[cursor_field] = last
        return items

    def _fdk_order_includes(self):
        return f'{super()._fdk_order_includes()},gift_card'

    def _fdk_order_imported(self, order, data):
        super()._fdk_order_imported(order, data)
        card = data.get('gift_card') or {}
        if not card.get('id') or not card.get('code'):
            return
        key = f"gift_card:{card['id']}"
        if self.env['om.foodics.loyalty.card']._connector_find(self, key):
            return
        if self._fdk_gift_card(card, partner=order.partner_id):
            self._fdk_gift_card_opened(key, card['id'])

    def _fdk_gift_card_opened(self, key, card_id):
        """ The transactions of the gift card made from an order are in its balance: counted, never added. """
        try:
            items = list(self._fdk_client().list('gift_card_transactions', {'filter[gift_card_id]': card_id}))
        except FoodicsAuthError:
            return
        for data in items:
            self._fdk_apply_transaction('gift_card', data, key, self.currency_id.round(_amount(data.get('amount'))),
                                        {key})

    def _fdk_gift_card(self, data, partner=None):
        """ A new Odoo gift card for the Foodics gift card ``data`` (code and balance). """
        if not data.get('id') or not data.get('code'):
            return self.env['loyalty.card']
        return self._fdk_open_card(f"gift_card:{data['id']}", 'gift_card', self._fdk_gift_card_program(),
                                   partner or self.env['res.partner'], _amount(data.get('balance')),
                                   code=str(data['code']))

    # ------------------------------------------------------------------
    # Cards
    # ------------------------------------------------------------------

    def _fdk_open_card(self, key, kind, program, partner, points, code=None, expiration=None):
        """ A new card ``key`` with the balance of Foodics ``points``, and a line of its history. A code used
        by another card of Odoo is not taken (a mismatch says so). """
        Card = self.env['loyalty.card'].sudo().with_context(loyalty_no_mail=True)
        points = self.currency_id.round(points) if kind == 'gift_card' else points
        if code and Card.with_context(active_test=False).search_count([('code', '=', code)], limit=1):
            self._fdk_mismatch('other', self.env._(
                "The Foodics code %(code)s is the code of another card of Odoo: not imported.", code=code),
                reference=code)
            return Card
        vals = {'program_id': program.id, 'partner_id': partner.id or False, 'points': points,
                'expiration_date': expiration or False}
        if code:
            vals['code'] = code
        card = Card.create(vals)
        if not float_is_zero(points, precision_digits=4):
            self.env['loyalty.history'].sudo().create({
                'card_id': card.id, 'description': self.env._("Balance in Foodics"),
                'issued': max(points, 0.0), 'used': max(-points, 0.0)})
        self.env['om.foodics.loyalty.card']._connector_bind(self, key, card, {
            'kind': kind, 'balance': points, 'synced_points': card.points, 'odoo_use': 0.0,
            'name': code or partner.display_name or key})
        return card

    def _fdk_change_card(self, binding, change, description):
        """ Add ``change`` to the card of ``binding`` with a line of its history; what the card did in Odoo
        before is kept. Gives the line. """
        binding._fdk_note_odoo_use()
        card = binding.record_id.sudo().with_context(loyalty_no_mail=True)
        card.points += change
        binding.synced_points = card.points
        return self.env['loyalty.history'].sudo().create({
            'card_id': card.id, 'description': description,
            'issued': max(change, 0.0), 'used': max(-change, 0.0)})

    def _fdk_apply_transaction(self, kind, data, key, points, opened, counted_only=False):
        """ The Foodics transaction ``data`` of the card ``key`` is worth ``points``: what it adds since it was
        last counted goes to the card, once. A card made in this import (``opened``) or not made yet has it
        in its Foodics balance already; so has every card when the transactions are read for the first time
        (``counted_only``). """
        if not data.get('id'):
            return
        Transaction = self.env['om.foodics.loyalty.transaction']
        external_id = f"{kind}:{data['id']}"
        transaction = Transaction._connector_find(self, external_id)
        change = points - transaction.points
        if transaction and float_is_zero(change, precision_digits=4):
            return
        history = transaction.record_id
        binding = self.env['om.foodics.loyalty.card']._connector_find(self, key)
        if binding.record_id and not counted_only and key not in opened \
                and not float_is_zero(change, precision_digits=4):
            history = self._fdk_change_card(binding, change, self.env._(
                "Foodics transaction %(reference)s", reference=data['id']))
        Transaction._connector_bind(self, external_id, history, {
            'kind': kind, 'card_key': key, 'points': points, 'name': str(data['id'])})

    def _fdk_set_unused_cards(self, balances, opened):
        """ Without the Foodics transactions: the cards never used in Odoo take the Foodics balance; the other
        ones are left as they are (the check of the balances notes them). """
        Card = self.env['om.foodics.loyalty.card']
        for key, balance in balances.items():
            binding = Card._connector_find(self, key)
            if key in opened or not binding.record_id:
                continue
            binding._fdk_note_odoo_use()
            change = balance - binding.record_id.points
            if float_is_zero(binding.odoo_use, precision_digits=4) and not float_is_zero(change, precision_digits=4):
                self._fdk_change_card(binding, change, self.env._("Balance in Foodics"))

    def _fdk_check_balances(self, balances):
        """ The Odoo card should hold its Foodics balance and what it did in Odoo: else a mismatch, the card is
        not changed. """
        Card = self.env['om.foodics.loyalty.card']
        for key, balance in balances.items():
            binding = Card._connector_find(self, key)
            if not binding.record_id:
                continue
            binding._fdk_note_odoo_use()
            binding.write({'balance': balance, 'sync_date': fields.Datetime.now()})
            expected = balance + binding.odoo_use
            if float_compare(binding.record_id.points, expected, precision_digits=PRECISION):
                self._fdk_balance_mismatch(binding, expected)

    def _fdk_balance_mismatch(self, binding, expected):
        card = binding.record_id
        reference = card.code or binding.name
        message = self.env._(
            "The card %(card)s has %(odoo)s in Odoo; Foodics gives %(foodics)s, and %(change)s changed in Odoo, "
            "so %(expected)s was expected. The card is not changed: check it, or reset the balances from "
            "Foodics.", card=reference, odoo=round(card.points, 4), foodics=round(binding.balance, 4),
            change=round(binding.odoo_use, 4), expected=round(expected, 4))
        noted = self.env['om.connector.mismatch'].sudo().search_count([
            ('backend_model', '=', self._name), ('backend_id', '=', self.id), ('reference', '=', reference),
            ('message', '=', message), ('checked', '=', False)], limit=1)
        if not noted:
            self._fdk_mismatch('other', message, reference=reference)

    def _fdk_reset_loyalty_balances(self):
        """ Every loyalty and gift card to its Foodics balance, with a line of its history; what was done in
        Odoo is no longer kept apart. """
        self.ensure_one()
        self._fdk_check_active()
        bindings = self.env['om.foodics.loyalty.card'].search([
            ('backend_id', '=', self.id), ('kind', 'in', ('points', 'gift_card')), ('record_id', '!=', False)])
        count = 0
        for binding in bindings:
            change = binding.balance - binding.record_id.points
            if not float_is_zero(change, precision_digits=4):
                self._fdk_change_card(binding, change, self.env._("Reset from Foodics"))
                count += 1
            binding.write({'odoo_use': 0.0, 'synced_points': binding.record_id.points})
        return self.env._("%(count)s balances reset from Foodics", count=count)

    # ------------------------------------------------------------------
    # Programs: made once, then the user's own (not changed by an import)
    # ------------------------------------------------------------------

    def _fdk_program(self, key, kind, program_type, vals):
        Binding = self.env['om.foodics.loyalty.program']
        program = Binding._fdk_record(self, key)
        if program:
            return program
        configs = self.branch_ids.record_id
        program = self.env['loyalty.program'].sudo().with_company(self.company_id).with_context(
            default_program_type=program_type).create({
                'company_id': self.company_id.id, 'communication_plan_ids': [Command.clear()],
                'pos_config_ids': [Command.set(configs.ids)], **vals})
        Binding._connector_bind(self, key, program, {'kind': kind, 'name': program.name})
        return program

    def _fdk_points_program(self, settings):
        """ The loyalty program of the Foodics loyalty settings: a point per currency unit (per order for
        punches), from the minimum order price; the reward of the settings for the points it needs. """
        punches = settings.get('loyalty_method') == 'punches'
        reward = self._fdk_reward_values(settings.get('loyalty_reward_type'), settings.get('loyalty_reward_value'),
                                         settings.get('loyalty_reward_maximum_amount'))
        return self._fdk_program('points', 'points', 'loyalty', {
            'name': self.env._("Foodics Loyalty"),
            'rule_ids': [Command.clear(), Command.create({
                'reward_point_mode': 'order' if punches else 'money', 'reward_point_amount': 1,
                'minimum_amount': _amount(settings.get('loyalty_minimum_order_price'))})],
            'reward_ids': [Command.clear(), Command.create({
                **reward, 'required_points': _amount(settings.get('loyalty_reward_required_points')) or 1})],
        })

    def _fdk_reward_program(self, reward_type, amount, maximum):
        """ The coupon program of the Foodics rewards of one kind (percentage or amount, value, maximum). """
        reward = self._fdk_reward_values(reward_type, amount, maximum)
        value = (f"{reward['discount']:g}%" if reward['discount_mode'] == 'percent'
                 else f"{reward['discount']:g} {self.currency_id.name}")
        key = f"reward:{reward['discount_mode']}:{reward['discount']:g}:{reward['discount_max_amount']:g}"
        return self._fdk_program(key, 'reward', 'coupons', {
            'name': self.env._("Foodics Reward %(value)s", value=value),
            'reward_ids': [Command.clear(), Command.create({**reward, 'required_points': 1})],
        })

    def _fdk_gift_card_program(self):
        return self._fdk_program('gift_card', 'gift_card', 'gift_card', {'name': self.env._("Foodics Gift Cards")})

    @staticmethod
    def _fdk_reward_values(reward_type, value, maximum):
        percent = int(_amount(reward_type) or REWARD_PERCENT) == REWARD_PERCENT
        return {
            'reward_type': 'discount', 'discount_applicability': 'order',
            'discount_mode': 'percent' if percent else 'per_order',
            'discount': _amount(value) or (10.0 if percent else 1.0),
            'discount_max_amount': _amount(maximum) if percent else 0.0,
        }
