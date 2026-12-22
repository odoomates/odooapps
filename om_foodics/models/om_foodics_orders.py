import logging
from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero, float_round

from ..tools import FoodicsAuthError

_logger = logging.getLogger(__name__)

ORDER_INCLUDES = ','.join([
    'branch', 'customer', 'original_order', 'discount', 'table',
    'payments.payment_method',
    'charges.charge', 'charges.taxes',
    'products.product', 'products.discount', 'products.taxes',
    'products.options.modifier_option', 'products.options.taxes',
    'combos.combo_size', 'combos.combo_size.combo', 'combos.discount',
    'combos.products.product', 'combos.products.discount', 'combos.products.taxes',
    'combos.products.options.modifier_option', 'combos.products.options.taxes',
])
STATUS_CLOSED = 4
STATUS_RETURNED = 5
# product lines not sold: pending, active, moved to another order, void, declined
SKIPPED_LINE_STATUSES = {1, 2, 4, 5, 7}
ORDER_TYPES = {1: 'Dine In', 2: 'Pick Up', 3: 'Delivery', 4: 'Drive Thru'}
# a difference above this between the Odoo order and Foodics is noted in the mismatches
MISMATCH_TOLERANCE = 0.05
# the days older than this are closed in Foodics without asking it
DAYS_SURELY_CLOSED = 3


def _num(value):
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    # ------------------------------------------------------------------
    # Which days to import
    # ------------------------------------------------------------------

    def _fdk_schedule_orders(self):
        """ Queue the closed business days of every branch not imported yet (the scheduled sync). """
        jobs = self.env['om.connector.job']
        for backend in self:
            if backend.mode == 'switched' or backend.state != 'connected' or not backend.start_date:
                continue
            today = backend._fdk_today()
            for branch in backend.branch_ids.filtered('import_orders'):
                day = max(backend.start_date, (branch.last_day + timedelta(days=1)) if branch.last_day
                          else backend.start_date)
                while day < today + timedelta(days=1) and backend._fdk_day_closed(branch, day, today):
                    jobs |= backend._fdk_enqueue_day(branch, day)
                    day += timedelta(days=1)
        return jobs

    def _fdk_day_closed(self, branch, day, today):
        """ The business day ``day`` of ``branch`` is closed in Foodics: its sales are final. """
        if day <= today - timedelta(days=DAYS_SURELY_CLOSED):
            return True
        try:
            days = list(self._fdk_client().list('branch_business_days', {
                'filter[branch_id]': branch.external_id, 'filter[business_date]': fields.Date.to_string(day)}))
        except FoodicsAuthError:
            # no operations.read scope: a day before yesterday is closed
            return day < today - timedelta(days=1)
        if not days:
            return day < today - timedelta(days=1)
        return all(d.get('closed_at') for d in days)

    def _fdk_schedule_master(self):
        jobs = self.env['om.connector.job']
        for backend in self.filtered(lambda b: b.mode != 'switched' and b.state == 'connected'):
            jobs |= backend._connector_enqueue_once('_connector_job_import_menu', name=self.env._("Import the menu"))
            jobs |= backend._connector_enqueue_once('_connector_job_import_customers',
                                                    name=self.env._("Import the customers"))
        return jobs

    def _fdk_enqueue_day(self, branch, day, summary=False, final=False):
        """ Queue the import of the business day ``day`` of ``branch``. """
        self.ensure_one()
        date = fields.Date.to_string(day)
        return self._connector_enqueue(
            '_connector_job_import_day',
            {'branch': branch.id, 'date': date, 'summary': summary, 'final': final,
             'queued': fields.Datetime.to_string(fields.Datetime.now())},
            name=self.env._("Sales of %(branch)s on %(date)s", branch=branch.name, date=date),
            dedupe_key=f'day:{branch.id}:{date}', priority=20)

    def _fdk_enqueue_range(self, date_from, date_to, summary=False, final=False):
        self.ensure_one()
        self._fdk_check_active()
        jobs = self.env['om.connector.job']
        day = date_from
        while day <= date_to:
            for branch in self.branch_ids.filtered('import_orders'):
                jobs |= self._fdk_enqueue_day(branch, day, summary=summary, final=final)
            day += timedelta(days=1)
        return jobs

    # ------------------------------------------------------------------
    # Import a business day
    # ------------------------------------------------------------------

    def _connector_job_import_day(self, job):
        return job.backend._fdk_job_import_day(job.payload or {})

    def _fdk_job_import_day(self, payload):
        self.ensure_one()
        self._fdk_check_active()
        branch = self.env['om.foodics.branch'].browse(payload.get('branch')).exists()
        if not branch:
            return self.env._("The branch is not linked anymore.")
        day = fields.Date.to_date(payload['date'])
        return self._fdk_import_day(branch, day, summary=payload.get('summary'), final=payload.get('final'))

    def _fdk_order_includes(self):
        """ The objects read with the orders; the bridges add theirs (the cashiers, the gift cards). """
        return ORDER_INCLUDES

    def _fdk_fetch_day(self, branch, day):
        date = fields.Date.to_string(day)
        includes = self._fdk_order_includes()
        return self._connector_receive('day', f'{branch.external_id}:{date}', lambda: list(
            self._fdk_client().list_orders({'filter[branch_id]': branch.external_id,
                                            'filter[business_date]': date, 'include': includes})),
            reference=f'{branch.name} {date}')

    def _fdk_import_day(self, branch, day, summary=False, final=False):
        """ Import the sales of one business day of one branch into its point of sale: the orders not
        imported yet, in one session per day or per till (closed after), or in one summary order. """
        self.ensure_one()
        orders = self._fdk_fetch_day(branch, day) or []
        day_record = self._fdk_day_record(branch, day, orders)
        new = [o for o in orders if self._fdk_order_to_import(o)]
        # the sales before the returns, by reference
        new.sort(key=lambda o: (o.get('status') != STATUS_CLOSED, str(o.get('reference') or ''), o.get('id')))
        config = self._fdk_branch_config(branch)
        self._fdk_prepare_methods(new, branch, config)
        imported = 0
        if new and summary:
            imported = self._fdk_import_summary(branch, day, config, new)
        elif new and self.session_mode == 'till':
            groups = self._fdk_till_groups(branch, day, new, final)
            if groups is None:
                return self.env._("A till of %(branch)s is still open on %(date)s: imported later.",
                                  branch=branch.name, date=day)
            for key, till, group in groups:
                session = self._fdk_open_session(branch, config, key, 'till' if till else 'day', day, till)
                imported += sum(1 for data in group if self._fdk_import_order(data, session, branch))
                self._fdk_close_session(session, [till] if till else [])
        elif new:
            session = self._fdk_open_session(branch, config, f'day:{branch.external_id}:{day}', 'day', day)
            imported = sum(1 for data in new if self._fdk_import_order(data, session, branch))
            self._fdk_close_session(session, self._fdk_day_tills(branch, day))
        day_record.write({'imported_on': fields.Datetime.now()})
        day_record._compute_odoo()
        if not branch.last_day or branch.last_day < day:
            branch.last_day = day
        self.with_context(om_foodics_switching=True).last_order_import = fields.Datetime.now()
        return self.env._("%(count)s orders imported, %(total)s Foodics orders", count=imported, total=len(orders))

    def _fdk_order_to_import(self, data):
        """ The Foodics order ``data`` is a sale or a return not imported yet. A returned order without
        an original order is the sale itself, returned as a whole: its refund is imported when the sale
        was imported before (an earlier day); else the sale and its return cancel out, nothing comes. """
        status = data.get('status')
        if status not in (STATUS_CLOSED, STATUS_RETURNED):
            return False
        Binding = self.env['om.foodics.order']
        sold = bool(Binding._connector_find(self, data['id']))
        if status == STATUS_RETURNED and not (data.get('original_order') or {}).get('id'):
            return sold and not Binding._connector_find(self, f"{data['id']}:return")
        return not sold

    def _fdk_order_external_id(self, data):
        """ The key of the link of an order: its Foodics ID; ``<id>:return`` for the refund of a sale
        returned as a whole. """
        if data.get('status') == STATUS_RETURNED and not (data.get('original_order') or {}).get('id'):
            return f"{data['id']}:return"
        return data['id']

    def _fdk_order_sign(self, data):
        """ 1 for a sale, -1 for a return, 0 for an order returned as a whole whose sale was never
        imported (they cancel out). """
        status = data.get('status')
        if status == STATUS_CLOSED:
            return 1
        if status != STATUS_RETURNED:
            return 0
        if (data.get('original_order') or {}).get('id'):
            return -1
        return -1 if self.env['om.foodics.order']._connector_find(self, data['id']).filtered(
            lambda b: b.kind != 'return') else 0

    def _fdk_day_record(self, branch, day, orders):
        Day = self.env['om.foodics.day']
        signs = [(o, self._fdk_order_sign(o)) for o in orders]
        vals = {
            'foodics_count': sum(1 for _o, sign in signs if sign > 0),
            'foodics_return_count': sum(1 for _o, sign in signs if sign < 0),
            'foodics_total': sum(sign * abs(_num(o.get('total_price'))) for o, sign in signs),
            'skipped_count': sum(1 for _o, sign in signs if not sign),
        }
        record = Day.search([('branch_id', '=', branch.id), ('business_date', '=', day)], limit=1)
        if record:
            record.write(vals)
            return record
        return Day.create({'backend_id': self.id, 'branch_id': branch.id, 'business_date': day, **vals})

    def _fdk_prepare_methods(self, orders, branch, config):
        """ Every payment method of ``orders`` is mapped, and in the point of sale. """
        ids = {(p.get('payment_method') or {}).get('id') for o in orders for p in o.get('payments') or []} - {None}
        if any(not self._fdk_payment_method(branch, method_id) for method_id in ids):
            self._fdk_import_payment_methods()
            self.action_create_payment_methods()
        methods = self._fdk_branch_methods(branch)
        if methods - config.payment_method_ids and not config.has_active_session:
            config.sudo().payment_method_ids = [Command.link(m.id) for m in methods - config.payment_method_ids]

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------

    def _fdk_till_groups(self, branch, day, orders, final):
        """ The orders of ``day`` by Foodics till: ``[(key, till, orders)]`` in the order the tills were
        opened, the orders of no till last in the day session. None while a till is open. """
        tills = list(self._fdk_client().list('tills', {
            'filter[branch_id]': branch.external_id, 'filter[business_date]': fields.Date.to_string(day),
            'include': 'device,user'}))
        if any(not t.get('closed_at') for t in tills) and not final:
            return None
        tills.sort(key=lambda t: t.get('opened_at') or '')
        by_till = defaultdict(list)
        rest = []
        for data in orders:
            till = self._fdk_till_of(data, tills)
            if till:
                by_till[till['id']].append(data)
            else:
                rest.append(data)
        groups = [(f"till:{t['id']}", t, by_till[t['id']]) for t in tills if by_till[t['id']]]
        if rest:
            groups.append((f'day:{branch.external_id}:{day}', None, rest))
        return groups

    def _fdk_day_tills(self, branch, day):
        """ The tills of ``branch`` on ``day`` (their cash counts), or none when Foodics does not give them
        (no operations.read scope). """
        try:
            return list(self._fdk_client().list('tills', {
                'filter[branch_id]': branch.external_id, 'filter[business_date]': fields.Date.to_string(day)}))
        except FoodicsAuthError:
            return []

    def _fdk_till_of(self, data, tills):
        when = str(data.get('closed_at') or data.get('created_at') or '')[:19]
        device = ((data.get('meta') or {}).get('foodics') or {}).get('device_id')
        within = [t for t in tills if str(t.get('opened_at') or '')[:19] <= when
                  <= str(t.get('closed_at') or '9999')[:19]]
        same_device = [t for t in within if device and (t.get('device') or {}).get('id') == device]
        if same_device:
            return same_device[0]
        return within[0] if len(within) == 1 else None

    def _fdk_open_session(self, branch, config, key, kind, day, till=None):
        """ The open Odoo session of the Foodics day or till ``key``; a new one when it was closed
        already (orders added in Foodics after the import). """
        Binding = self.env['om.foodics.session']
        binding = Binding._connector_find(self, key)
        number = 1
        while binding and binding.record_id.state == 'closed':
            number += 1
            binding = Binding._connector_find(self, f'{key}:{number}')
        if binding and binding.record_id:
            return binding
        external_id = key if number == 1 else f'{key}:{number}'
        other = self.env['pos.session'].sudo().search([('config_id', '=', config.id), ('state', '!=', 'closed')])
        if other:
            raise UserError(self.env._(
                "The point of sale %(pos)s has an open session (%(session)s): close it, then import the sales of "
                "%(branch)s again.", pos=config.name, session=other[0].name, branch=branch.name))
        opened = self._fdk_datetime((till or {}).get('opened_at')) or datetime.combine(day, time(0, 0)) \
            - self._fdk_offset()
        closed = self._fdk_datetime((till or {}).get('closed_at')) or datetime.combine(day, time(23, 59)) \
            - self._fdk_offset()
        session = self.env['pos.session'].sudo().with_company(self.company_id).create(
            {'config_id': config.id, 'user_id': self.env.user.id})
        session.set_opening_control(session.cash_register_balance_start, '')
        session.write({'start_at': opened})
        name = f"{branch.name} {day}" + (f" ({(till.get('user') or {}).get('name') or till['id']})" if till else '')
        binding = Binding.create({'backend_id': self.id, 'external_id': external_id, 'record_id': session.id,
                                  'branch_id': branch.id, 'business_date': day, 'kind': kind, 'name': name,
                                  'opened_at': opened, 'closed_at': closed})
        self._fdk_session_opened(binding, till)
        return binding

    def _fdk_session_opened(self, binding, till):
        """ Hook: the Odoo session of a Foodics day or ``till`` was opened (the staff bridge sets its
        cashier). """

    def _fdk_close_session(self, binding, tills=None):
        """ Close the session as a cashier would; the closing entry is dated on the business day. The cash
        counted is what Odoo expects, plus the difference Foodics found when counting the ``tills`` (the
        Foodics till of the session, or the tills of the day); without till counts, what Odoo expects. """
        session = binding.record_id
        if session.state == 'closed':
            return
        session.write({'stop_at': binding.closed_at or fields.Datetime.now()})
        if session.config_id.cash_control:
            # Odoo computes these from the orders only (not their payments, nor the cash counted): read again
            computed = ['cash_register_balance_end', 'cash_register_difference']
            session.invalidate_recordset(computed)
            difference = self._fdk_cash_difference(binding, tills or [])
            session.cash_register_balance_end_real = session.cash_register_balance_end + (difference or 0.0)
            session.invalidate_recordset(computed)
        session.with_context(om_foodics_date=fields.Date.to_string(binding.business_date)) \
            .action_pos_session_closing_control()
        if session.state != 'closed':
            raise UserError(self.env._("The session %(session)s could not be closed: its entry is not balanced.",
                                       session=session.name))

    def _fdk_cash_difference(self, binding, tills):
        """ The cash difference of the Foodics ``tills`` (counted minus expected, summed), kept on the
        session link; None without a till count, or when an earlier session of the same day or till took
        it already (orders added after the import). """
        counts = [(_num(t['closing_amount']), _num(t['estimated_cash'])) for t in tills
                  if t.get('closed_at') and t.get('closing_amount') is not None
                  and t.get('estimated_cash') is not None]
        if not counts:
            return None
        domain = [('backend_id', '=', self.id), ('id', '!=', binding.id), ('till_counted', '=', True)]
        if binding.kind == 'till':
            key = f"till:{tills[0]['id']}"
            domain += ['|', ('external_id', '=', key), ('external_id', '=like', f'{key}:%')]
        else:
            domain += [('branch_id', '=', binding.branch_id.id), ('business_date', '=', binding.business_date),
                       ('kind', '!=', 'till')]
        if self.env['om.foodics.session'].search_count(domain, limit=1):
            return None
        counted = sum(count for count, _expected in counts)
        expected = sum(expected for _count, expected in counts)
        difference = self.currency_id.round(counted - expected)
        binding.write({'till_counted': True, 'cash_counted': counted, 'cash_expected': expected,
                       'cash_difference': difference})
        if not float_is_zero(difference, precision_rounding=self.currency_id.rounding):
            binding.record_id.message_post(body=self.env._(
                "Cash counted in Foodics: %(counted)s for %(expected)s expected, a difference of %(difference)s.",
                counted=counted, expected=expected, difference=difference))
        return difference

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def _fdk_import_order(self, data, session_binding, branch):
        """ Make the paid POS order of the Foodics order ``data`` in the session; a refund for a return.
        Gives the order, or None when it is not imported (noted in the mismatches). """
        Binding = self.env['om.foodics.order']
        is_return = data.get('status') == STATUS_RETURNED
        external_id = self._fdk_order_external_id(data)
        # the sale returned: the original order, or the order itself returned as a whole
        original = Binding._fdk_record(self, (data.get('original_order') or {}).get('id') or data['id']) \
            if is_return else self.env['pos.order']
        reference = str(data.get('reference') or data.get('number') or data['id'])
        built = self._fdk_build_order(data, is_return, branch)
        if built is None:
            return None
        lines, payments, target, foodics_total, tip = built
        session = session_binding.record_id
        vals = {
            'session_id': session.id,
            'company_id': self.company_id.id,
            'date_order': self._fdk_datetime(data.get('closed_at')) or self._fdk_datetime(data.get('created_at'))
            or session_binding.closed_at,
            'partner_id': self._fdk_customer(data.get('customer')).id if data.get('customer') else False,
            'pos_reference': self.env._("Foodics %(reference)s", reference=reference),
            'general_customer_note': self._fdk_order_note(data, reference),
            # signed: the totals of a refund are computed negative
            'amount_tax': 0.0, 'amount_total': target, 'amount_paid': 0.0, 'amount_return': 0.0,
            'lines': [Command.create({k: v for k, v in line.items() if not k.startswith('_')}) for line in lines],
        }
        vals = self._fdk_order_vals(data, vals, branch)
        order = self.env['pos.order'].sudo().with_company(self.company_id).create(vals)
        self._fdk_link_lines(order, lines, original)
        adjustment = self._fdk_adjust(order, target, reference)
        for payment in payments:
            order.add_payment({**payment, 'pos_order_id': order.id})
        order.action_pos_order_paid()
        order._create_order_picking()
        order._compute_total_cost_in_real_time()
        Binding.create({
            'backend_id': self.id, 'external_id': external_id, 'record_id': order.id, 'name': reference,
            'branch_id': branch.id, 'business_date': fields.Date.to_date(data.get('business_date'))
            or session_binding.business_date,
            'kind': 'return' if is_return else 'order', 'foodics_total': foodics_total, 'adjustment': adjustment,
            'tip': tip, 'sync_date': fields.Datetime.now(),
        })
        self._fdk_order_imported(order, data)
        if is_return and not original:
            self._fdk_mismatch('other', self.env._(
                "The return %(reference)s does not refer to an order imported in Odoo: it is a refund without "
                "its original order.", reference=reference), reference=reference)
        return order

    def _fdk_order_note(self, data, reference):
        parts = [self.env._("Foodics %(reference)s", reference=reference)]
        if data.get('type') in ORDER_TYPES:
            parts.append(ORDER_TYPES[data['type']])
        if data.get('table'):
            parts.append(self.env._("Table %(table)s", table=data['table'].get('name') or ''))
        if data.get('guests'):
            parts.append(self.env._("%(count)s guests", count=data['guests']))
        for key in ('kitchen_notes', 'customer_notes'):
            if data.get(key):
                parts.append(str(data[key]))
        return ' · '.join(parts)

    def _fdk_order_imported(self, order, data):
        """ Hook: the POS order ``order`` of the Foodics order ``data`` is made (the loyalty bridge keeps
        the gift card sold with it). """

    def _fdk_order_vals(self, data, vals, branch):
        """ Hook: the values of the POS order of the Foodics order ``data`` (the restaurant bridge adds the
        table and the guests). """
        return vals

    def _fdk_build_order(self, data, is_return, branch):
        """ ``(lines, payments, target, foodics_total, tip)`` of a Foodics order: the line values, the
        payment values, the total the Odoo order must reach (what was paid), the total in Foodics and the
        tips in the payments (signed). Gives None when the order is not paid (a mismatch says so). """
        sign = -1 if is_return else 1
        reference = str(data.get('reference') or data['id'])
        lines = self._fdk_order_lines(data, sign)
        total = abs(_num(data.get('total_price')))
        payments = self._fdk_order_payments(data, sign, branch, reference)
        if payments is None:
            return None
        paid = sum(abs(payment['amount']) for payment in payments)
        tips = sum(payment.pop('_tips') for payment in payments)
        if not payments:
            if float_is_zero(total, precision_rounding=self.currency_id.rounding):
                return lines, [], 0.0, 0.0, 0.0
            self._fdk_mismatch('total', self.env._(
                "The order %(reference)s has no payment in Foodics: it is not imported.", reference=reference),
                reference=reference)
            return None
        rounding = self.currency_id.rounding
        tip = 0.0
        if tips and float_compare(paid, total + tips, precision_rounding=rounding) == 0:
            tip = tips
            lines.append(self._fdk_line(self._fdk_service_product('tip'), sign, tips, 0.0, self.env['account.tax']))
        elif abs(paid - total) > MISMATCH_TOLERANCE:
            self._fdk_mismatch('total', self.env._(
                "The order %(reference)s was paid %(paid)s for a total of %(total)s in Foodics: the Odoo order "
                "follows the payments.", reference=reference, paid=paid, total=total), reference=reference)
        return lines, payments, sign * paid, sign * total, sign * tip

    def _fdk_order_payments(self, data, sign, branch, reference):
        """ The payment values of a Foodics order (with their tips in ``_tips``), or None when it cannot be
        imported: paid on a customer account without a customer (a mismatch says so). """
        payments = []
        for payment in data.get('payments') or []:
            amount = abs(_num(payment.get('amount')))
            if float_is_zero(amount, precision_rounding=self.currency_id.rounding):
                continue
            foodics_method = payment.get('payment_method') or {}
            method = self._fdk_payment_method(branch, foodics_method.get('id'))
            if not method:
                raise UserError(self.env._(
                    "The payment method %(method)s of Foodics is not mapped to an Odoo payment method.",
                    method=foodics_method.get('name') or '?'))
            if method.split_transactions and not data.get('customer'):
                self._fdk_mismatch('total', self.env._(
                    "The order %(reference)s is paid on a customer account without a customer: it is not "
                    "imported.", reference=reference), reference=reference)
                return None
            payments.append({
                'amount': sign * amount,
                'payment_method_id': method.id,
                'payment_date': self._fdk_datetime(payment.get('added_at')) or self._fdk_datetime(
                    data.get('closed_at')) or fields.Datetime.now(),
                'name': foodics_method.get('name') or method.name,
                '_tips': abs(_num(payment.get('tips'))),
            })
        return payments

    def _fdk_order_lines(self, data, sign):
        products = [p for p in data.get('products') or [] if p.get('status') not in SKIPPED_LINE_STATUSES]
        combos = data.get('combos') or []
        combo_products = [cp for combo in combos for cp in combo.get('products') or []
                          if cp.get('status') not in SKIPPED_LINE_STATUSES]
        sold = sum(abs(_num(p.get('total_price'))) for p in products + combo_products)
        order_discount = abs(_num(data.get('discount_amount')))
        order_share = min(order_discount / sold, 1.0) if sold else 0.0
        lines = []
        for product in products:
            lines += self._fdk_product_lines(product, order_share, sign)
        for combo in combos:
            lines += self._fdk_combo_lines(combo, order_share, sign)
        for charge in data.get('charges') or []:
            charge_data = charge.get('charge') or {}
            product = self._fdk_charge_product(charge_data) if charge_data.get('id') \
                else self._fdk_service_product('charge')
            lines.append(self._fdk_line(product, sign, abs(_num(charge.get('amount'))), 0.0,
                                        self._fdk_taxes_of(charge.get('taxes')), name=charge_data.get('name')))
        rounding = _num(data.get('rounding_amount'))
        if rounding:
            lines.append(self._fdk_line(self._fdk_service_product('rounding'), 1, sign * rounding, 0.0,
                                        self.env['account.tax']))
        return lines

    def _fdk_product_lines(self, data, order_share, sign, combo_parent=None):
        """ The lines of a Foodics order product: the product, then its priced options; free options go
        into the note of the product line. """
        quantity = abs(_num(data.get('quantity'))) or 1.0
        unit_price = abs(_num(data.get('unit_price')))
        options = data.get('options') or []
        discount = data.get('discount') or {}
        with_options = bool(discount.get('include_modifiers'))
        options_total = sum(abs(_num(o.get('total_price'))) for o in options)
        discountable = quantity * unit_price + (options_total if with_options else 0.0)
        product_share = min(abs(_num(data.get('discount_amount'))) / discountable, 1.0) if discountable else 0.0
        notes = [str(data['kitchen_notes'])] if data.get('kitchen_notes') else []
        option_lines = []
        for option in options:
            option_data = option.get('modifier_option') or {}
            option_price = abs(_num(option.get('unit_price')))
            if float_is_zero(option_price, precision_rounding=self.currency_id.rounding):
                if option_data.get('name'):
                    notes.append(option_data['name'])
                continue
            option_total = abs(_num(option.get('total_price')))
            option_qty = option_total / option_price if option_total else quantity * (_num(option.get('quantity')) or 1)
            share = 1 - (1 - (product_share if with_options else 0.0)) * (1 - order_share)
            option_lines.append(self._fdk_line(
                self._fdk_line_product(option_data, 'option'), sign * option_qty, option_price, share * 100,
                self._fdk_taxes_of(option.get('taxes')), combo_parent=combo_parent))
        share = 1 - (1 - product_share) * (1 - order_share)
        product = self._fdk_line_product(data.get('product') or {}, 'product')
        line = self._fdk_line(product, sign * quantity, unit_price, share * 100, self._fdk_taxes_of(data.get('taxes')),
                              note=', '.join(notes), combo_parent=combo_parent)
        return [line] + option_lines

    def _fdk_combo_lines(self, combo, order_share, sign):
        """ An Odoo combo line (price 0) with the products of the combo as its items, when the combo is
        known; else the products alone. """
        size = combo.get('combo_size') or {}
        combo_id = (size.get('combo') or {}).get('id') or (combo.get('combo') or {}).get('id')
        product = self.env['om.foodics.product']._fdk_record(self, f"{combo_id}:{size.get('id')}") \
            if combo_id and size.get('id') else self.env['product.product']
        lines = []
        parent = None
        if product:
            parent = object()
            lines.append(self._fdk_line(product, sign * (abs(_num(combo.get('quantity'))) or 1.0), 0.0, 0.0,
                                        self.env['account.tax'], key=parent))
        for item in combo.get('products') or []:
            if item.get('status') not in SKIPPED_LINE_STATUSES:
                lines += self._fdk_product_lines(item, order_share, sign, combo_parent=parent)
        return lines

    def _fdk_line_product(self, data, kind):
        """ The Odoo product of a product or modifier option of an order line. """
        product = self.env['om.foodics.product']._fdk_record(self, data.get('id')) if data.get('id') else None
        if product:
            return product
        if data.get('id'):
            product = self._fdk_product(data, kind=kind)
            if product:
                return product
        name = data.get('name') or data.get('sku') or data.get('id') or '?'
        self._fdk_mismatch('product', self.env._(
            "The Foodics item %(name)s is not an Odoo product: the line took %(product)s.", name=name,
            product=self._fdk_service_product('unknown').display_name), reference=data.get('sku') or name)
        return self._fdk_service_product('unknown')

    def _fdk_line(self, product, qty, price_unit, discount, taxes, name=None, note=None, combo_parent=None, key=None):
        """ The values of a POS order line, with its amounts. ``key`` names a combo line; ``combo_parent``
        the key of the combo line of an item. """
        discount = float_round(max(min(discount, 100.0), 0.0), precision_digits=6)
        taxes = taxes.filtered(lambda t: t.company_id == self.company_id) if taxes else taxes
        result = taxes.compute_all(price_unit * (1 - discount / 100.0), self.currency_id, qty, product=product) \
            if taxes else None
        subtotal = result['total_excluded'] if result else self.currency_id.round(price_unit * (1 - discount / 100.0)
                                                                                   * qty)
        return {
            'product_id': product.id,
            'full_product_name': name or product.display_name,
            'qty': qty,
            'price_unit': price_unit,
            'discount': discount,
            'tax_ids': [Command.set(taxes.ids)] if taxes else [],
            'price_subtotal': subtotal,
            'price_subtotal_incl': result['total_included'] if result else subtotal,
            'customer_note': note or False,
            '_key': key,
            '_parent': combo_parent,
        }

    def _fdk_link_lines(self, order, lines, original):
        """ The combo items to their combo line, the refunded lines to the lines of the original order. """
        records = order.lines.sorted('id')
        keys = {line['_key']: records[index] for index, line in enumerate(lines) if line.get('_key')}
        for index, line in enumerate(lines):
            if line.get('_parent') in keys:
                records[index].combo_parent_id = keys[line['_parent']]
        if not original:
            return
        left = {line: line.qty - sum(line.refund_orderline_ids.mapped('qty')) * -1 for line in original.lines}
        for record in records:
            if record.qty >= 0:
                continue
            match = next((line for line, qty in left.items()
                          if line.product_id == record.product_id and qty >= -record.qty), None)
            if match:
                record.refunded_orderline_id = match
                left[match] += record.qty

    def _fdk_adjust(self, order, target, reference):
        """ An adjustment line without tax when the total of the order is not ``target`` (cents of
        rounding, discounts taxed before the discount); gives its amount. """
        order._compute_prices()
        difference = self.currency_id.round(target - order.amount_total)
        if float_is_zero(difference, precision_rounding=self.currency_id.rounding):
            return 0.0
        values = self._fdk_line(self._fdk_service_product('adjustment'), 1, difference, 0.0, self.env['account.tax'])
        order.lines = [Command.create({k: v for k, v in values.items() if not k.startswith('_')})]
        order._compute_prices()
        if abs(difference) > MISMATCH_TOLERANCE:
            self._fdk_mismatch('total', self.env._(
                "The order %(reference)s got an adjustment of %(amount)s to equal its Foodics total.",
                reference=reference, amount=difference), reference=reference)
        return difference

    # ------------------------------------------------------------------
    # Daily summaries (history of a switch)
    # ------------------------------------------------------------------

    def _fdk_import_summary(self, branch, day, config, orders):
        """ One closed session with one order for the day: the lines of every order added up by product,
        price and taxes, the payments by method. The reports and the accounting of the day are right; the
        orders one by one are not in Odoo. The orders paid on a customer account come one by one in the same
        session: the account of the customer is debited. """
        grouped = {}
        payments = defaultdict(float)
        target = 0.0
        counted = []
        full = [data for data in orders if self._fdk_pays_later(data, branch)]
        for data in orders:
            if data in full:
                continue
            built = self._fdk_build_order(data, data.get('status') == STATUS_RETURNED, branch)
            if built is None:
                continue
            lines, order_payments, order_target, _foodics_total, tip = built
            target += order_target
            counted.append((data, tip))
            for line in lines:
                key = (line['product_id'], tuple(sorted(line['tax_ids'][0][2])) if line['tax_ids'] else (),
                       line['price_unit'], line['discount'], line['qty'] < 0)
                if key in grouped:
                    grouped[key]['qty'] += line['qty']
                    grouped[key]['price_subtotal'] += line['price_subtotal']
                    grouped[key]['price_subtotal_incl'] += line['price_subtotal_incl']
                else:
                    grouped[key] = {k: v for k, v in line.items() if not k.startswith('_')} | {
                        'customer_note': False}
            for payment in order_payments:
                payments[payment['payment_method_id']] += payment['amount']
        if not counted and not full:
            return 0
        key = f'summary:{branch.external_id}:{day}'
        session_binding = self._fdk_open_session(branch, config, key, 'summary', day)
        imported = sum(1 for data in full if self._fdk_import_order(data, session_binding, branch))
        if counted:
            self._fdk_summary_order(branch, day, session_binding, grouped, payments, target, counted)
        self._fdk_close_session(session_binding, self._fdk_day_tills(branch, day))
        return imported + len(counted)

    def _fdk_pays_later(self, data, branch):
        """ The order ``data`` is paid (in part) on the account of its customer. """
        return any(self._fdk_payment_method(branch, (p.get('payment_method') or {}).get('id')).split_transactions
                   for p in data.get('payments') or [])

    def _fdk_summary_order(self, branch, day, session_binding, grouped, payments, target, counted):
        session = session_binding.record_id
        reference = self.env._("Summary %(branch)s %(date)s", branch=branch.name, date=day)
        order = self.env['pos.order'].sudo().with_company(self.company_id).create({
            'session_id': session.id, 'company_id': self.company_id.id, 'date_order': session_binding.closed_at,
            'pos_reference': reference, 'general_customer_note': self.env._(
                "Daily summary of %(count)s Foodics orders", count=len(counted)),
            'amount_tax': 0.0, 'amount_total': target, 'amount_paid': 0.0, 'amount_return': 0.0,
            'lines': [Command.create(line) for line in grouped.values() if line['qty']],
        })
        self._fdk_adjust(order, self.currency_id.round(target), reference)
        for method_id, amount in payments.items():
            if not float_is_zero(amount, precision_rounding=self.currency_id.rounding):
                order.add_payment({'pos_order_id': order.id, 'amount': amount, 'payment_method_id': method_id,
                                   'payment_date': session_binding.closed_at, 'name': reference})
        order.action_pos_order_paid()
        order._create_order_picking()
        self.env['om.foodics.order'].create([{
            'backend_id': self.id, 'external_id': self._fdk_order_external_id(data), 'record_id': order.id,
            'name': str(data.get('reference') or data['id']), 'branch_id': branch.id, 'business_date': day,
            'kind': 'summary', 'foodics_total': self._fdk_order_sign(data) * abs(_num(data.get('total_price'))),
            'tip': tip, 'sync_date': fields.Datetime.now(),
        } for data, tip in counted])
        for data, _tip in counted:
            self._fdk_order_imported(order, data)
        return order
