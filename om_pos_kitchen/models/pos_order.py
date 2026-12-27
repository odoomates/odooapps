import json
import logging
from collections import defaultdict
from types import SimpleNamespace

from psycopg2 import OperationalError

from odoo import api, fields, models
from odoo.exceptions import ConcurrencyError
from odoo.tools import SQL, float_compare

_logger = logging.getLogger(__name__)

PAID_STATES = ('paid', 'done')


def note_text(note):
    """ The notes of the Point of Sale are a plain text, or a JSON list of texts with a colour. """
    if not note:
        return ''
    try:
        parsed = json.loads(note)
    except ValueError:
        return note
    if not isinstance(parsed, list):
        return note
    return ", ".join(item if isinstance(item, str) else item.get('text', '') for item in parsed)


class PosOrder(models.Model):
    _inherit = 'pos.order'

    # ------------------------------------------------------------------
    # When the kitchen has to look at an order
    # ------------------------------------------------------------------

    @api.model
    def _process_order(self, order, existing_order):
        order_id = super()._process_order(order, existing_order)
        self.browse(order_id)._om_kitchen_touch()
        return order_id

    def process_saved_payments(self, order, existing_order):
        result = super().process_saved_payments(order, existing_order)
        existing_order._om_kitchen_touch()
        return result

    def action_pos_order_paid(self):
        result = super().action_pos_order_paid()
        self._om_kitchen_touch(paid=True)
        return result

    def write(self, vals):
        result = super().write(vals)
        if vals.get('state') == 'cancel' or not self._om_kitchen_header_fields().isdisjoint(vals):
            self._om_kitchen_touch()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_om_kitchen(self):
        """ A deleted order is a cancelled one for the kitchen. """
        tickets = self.env['om.pos.kitchen.ticket'].sudo().search([('order_id', 'in', self.ids)])
        for line in tickets.line_ids.filtered(lambda line: line.quantity > 0 and not line.done):
            line.write({'cancelled': line.cancelled + line.quantity, 'quantity': 0})
        tickets._kitchen_changed()

    @api.model
    def _om_kitchen_header_fields(self):
        """ The fields written on their own by the Point of Sale and shown on the card. """
        return {'floating_order_name', 'general_customer_note', 'internal_note', 'preset_time'}

    def _om_kitchen_touch(self, paid=False):
        """ Compare these orders with the kitchen screens, once, at the end of the transaction. """
        if not self:
            return
        precommit = self.env.cr.precommit
        pending = precommit.data.get('om_pos_kitchen.orders')
        if pending is None:
            pending = precommit.data['om_pos_kitchen.orders'] = {'orders': {}, 'origins': {}}
            precommit.add(self.sudo().browse()._om_kitchen_flush)
        for order_id in self.ids:
            pending['orders'][order_id] = paid or pending['orders'].get(order_id, False)
        # a split order says which of its preparation lines come from which old ones
        pending['origins'].update({new: old for old, new in self.env.context.get('om_kitchen_prep_pairs') or []})

    @api.model
    def _om_kitchen_flush(self):
        pending = self.env.cr.precommit.data.pop('om_pos_kitchen.orders', None)
        if not pending:
            return
        orders = self.browse(sorted(pending['orders'])).exists()
        # a paid refund takes dishes away from the order it refunds
        orders |= orders.filtered(lambda order: order.state in PAID_STATES).lines.refunded_orderline_id.order_id
        for order in orders.sorted('id'):
            if not order._om_kitchen_concerned():
                continue
            try:
                with self.env.cr.savepoint():
                    order._om_kitchen_sync(paid_now=pending['orders'].get(order.id), origins=pending['origins'])
            except (OperationalError, ConcurrencyError):
                raise  # two transactions at the same time: the request is done again
            except Exception:
                # an order is never refused because of the kitchen, but the kitchen is told
                _logger.exception("Order %s could not be sent to the kitchen screens", order.pos_reference)
                for screen in order.config_id.om_kitchen_screen_ids:
                    self.env['om.pos.kitchen.screen']._notify_screen(screen, [], message=self.env._(
                        "Order %s could not be shown here, ask the cashier.",
                        order.tracking_number or order.pos_reference))

    def _om_kitchen_concerned(self):
        self.ensure_one()
        return bool(self.config_id.om_kitchen_screen_ids) or bool(
            self.env['om.pos.kitchen.ticket'].search_count([('order_id', '=', self.id)], limit=1))

    # ------------------------------------------------------------------
    # What the order wants from the kitchen
    # ------------------------------------------------------------------

    def _om_kitchen_sources(self):
        """ The dishes of the order: one per preparation line, and one per paid order line for what was never sent
        before the payment. `wanted` is what has to be made. """
        self.ensure_one()
        prep_lines = (self.prep_order_ids.prep_line_ids | self.lines.prep_line_ids).sorted('id')
        sources = []
        sent = defaultdict(float)
        for prep_line in prep_lines:
            net = prep_line.quantity - prep_line.cancelled
            sent[prep_line.pos_order_line_id] += net
            sources.append(SimpleNamespace(
                key=f'prep:{prep_line.uuid}', prep_line=prep_line, line=prep_line.pos_order_line_id,
                product=prep_line.product_id, attributes=prep_line.attribute_value_ids,
                sent=prep_line.quantity, wanted=0 if self.state == 'cancel' else net,
                parent=prep_line.combo_parent_id or prep_line.pos_order_line_id.combo_parent_id,
                is_parent=bool(prep_line.combo_line_ids or prep_line.pos_order_line_id.combo_line_ids)))
        if self.state in PAID_STATES:
            for line in self.lines:
                left = max(line.qty - sent[line], 0)
                sources.append(SimpleNamespace(
                    key=f'line:{line.uuid}', prep_line=prep_lines.browse(), line=line,
                    product=line.product_id, attributes=line.attribute_value_ids,
                    sent=left, wanted=left, parent=line.combo_parent_id, is_parent=bool(line.combo_line_ids)))
        return sources

    def _om_kitchen_limit_paid(self, sources, dishes):
        """ A paid order wants the quantity of its lines, minus what was refunded. What is served stays served:
        the rest is taken away first. """
        by_line = defaultdict(list)
        for source in sources:
            by_line[source.line].append(source)
        for line, line_sources in by_line.items():
            total = 0
            if line:
                refunds = line.refund_orderline_ids.filtered(lambda refund: refund.order_id.state in PAID_STATES)
                total = max(line.qty + sum(refunds.mapped('qty')), 0)
            line_sources.sort(key=lambda source: not dishes.get(source.key, self.env['om.pos.kitchen.line']).done)
            for source in line_sources:
                source.wanted = min(source.wanted, total)
                total -= source.wanted

    # ------------------------------------------------------------------
    # Compare with the screens
    # ------------------------------------------------------------------

    def _om_kitchen_sync(self, paid_now=False, origins=None):
        """ Make the cards of the order say what the order says. Nothing is added up: it can run any number of
        times, after any change, and gives the same result. """
        self.ensure_one()
        # the same order from two devices: one after the other
        self.env.cr.execute(SQL("SELECT id FROM pos_order WHERE id = %s FOR NO KEY UPDATE", self.id))
        screens = self.config_id.om_kitchen_screen_ids
        tickets = self.env['om.pos.kitchen.ticket'].search([('order_id', '=', self.id)])
        changed = tickets.browse()
        for screen in screens | tickets.screen_id:
            changed |= self._om_kitchen_sync_screen(
                screen, tickets.filtered(lambda ticket, screen=screen: ticket.screen_id == screen),
                origins or {}, can_add=screen in screens, paid_now=paid_now)
        if changed:
            changed.exists()._kitchen_changed()

    def _om_kitchen_sync_screen(self, screen, tickets, origins, can_add, paid_now):
        self.ensure_one()
        Dish = self.env['om.pos.kitchen.line']
        digits = self.env['decimal.precision'].precision_get('Product Unit')
        sources = self._om_kitchen_sources()
        keys = [source.key for source in sources]
        dishes = {
            dish.source_key: dish
            for dish in Dish.search([('screen_id', '=', screen.id), ('source_key', 'in', keys)]) | tickets.line_ids
        }
        self._om_kitchen_adopt(sources, dishes)
        if self.state in PAID_STATES:
            self._om_kitchen_limit_paid(sources, dishes)
        shown = screen._shown_category_ids()
        changed = tickets.browse()
        # dishes of a combo made from the lines of the order: the new lines keep the stage of the old ones
        moved_dishes = []
        for source in sources:
            dish = dishes.get(source.key)
            if dish and source.prep_line and dish.sent_quantity > source.sent:
                moved_dishes.append([dish, dish.sent_quantity - source.sent])

        new_sources = []
        for source in sources:
            dish = dishes.get(source.key)
            if dish:
                changed |= self._om_kitchen_update_dish(dish, source, screen, shown, digits)
            elif (can_add and float_compare(source.wanted, 0, precision_digits=digits) > 0
                    and self._om_kitchen_can_add(source, screen, paid_now)
                    and self._om_kitchen_is_shown(source, sources, shown)):
                new_sources.append(source)

        known = set(keys)
        for key, dish in dishes.items():
            if key not in known and dish.quantity > 0 and not dish.done and self._om_kitchen_is_gone(key):
                dish.write({'cancelled': dish.cancelled + dish.quantity, 'quantity': 0})
                changed |= dish.ticket_id

        # dishes that came with another order (merged tables), then the new ones
        tickets = tickets.exists()
        arrived = Dish.browse([
            dish.id for key, dish in dishes.items() if key in known and dish.ticket_id.order_id != self])
        if arrived or new_sources:
            ticket = tickets.filtered('is_open')[-1:]
            joined = bool(ticket)
            if not ticket:
                ticket = tickets.create({'screen_id': screen.id, 'order_id': self.id, **self._om_kitchen_ticket_vals()})
                tickets |= ticket
            if arrived:
                left = arrived.ticket_id
                changed |= left
                arrived.write({'ticket_id': ticket.id})
                empty = left.filtered(lambda old: not old.line_ids)
                if empty:
                    for old in empty:
                        self.env['om.pos.kitchen.screen']._notify_screen(old.screen_id, old.ids)
                    changed -= empty
                    empty.unlink()
            Dish.create([
                self._om_kitchen_new_dish(source, screen, shown, ticket, joined, dishes, origins, moved_dishes)
                for source in new_sources
            ])
            changed |= ticket

        header = self._om_kitchen_ticket_vals()
        for ticket in tickets:
            vals = self._om_kitchen_changes(ticket, header)
            if vals:
                ticket.write(vals)
                changed |= ticket
        return changed

    def _om_kitchen_adopt(self, sources, dishes):
        """ The preparation line of a dish that was first seen at the payment can come later: it is the same
        dish, not a second one. """
        for source in sources:
            line_key = f'line:{source.line.uuid}'
            if source.prep_line and source.line and source.key not in dishes and line_key in dishes:
                dish = dishes.pop(line_key)
                dish.write({'source_key': source.key, 'sent_quantity': source.sent})
                dishes[source.key] = dish

    @api.model
    def _om_kitchen_is_gone(self, key):
        """ Whether the line behind a dish is really gone, and not simply in another order. """
        kind, uuid = key.split(':', 1)
        model = 'pos.prep.line' if kind == 'prep' else 'pos.order.line'
        return not self.env[model].search_count([('uuid', '=', uuid)], limit=1)

    @api.model
    def _om_kitchen_can_add(self, source, screen, paid_now):
        """ A screen starts with the orders sent after it was set up. """
        if source.prep_line:
            return source.prep_line.create_date >= screen.create_date
        return bool(paid_now)

    @api.model
    def _om_kitchen_is_shown(self, source, sources, shown):
        """ Whether a screen shows a dish: its category, and for a combo the choices instead of the combo. """
        def matches(product):
            categories = product.pos_categ_ids
            return bool(categories) and (shown is None or not shown.isdisjoint(categories.ids))

        if not matches(source.product):
            return False
        if not source.is_parent:
            return True
        parents = (source.prep_line, source.line)
        return not any(child.parent and child.parent in parents and matches(child.product) for child in sources)

    @api.model
    def _om_kitchen_changes(self, record, vals):
        """ The values that are not yet those of the record. """
        changes = {}
        for name, value in vals.items():
            current = record[name].id if record._fields[name].relational else record[name]
            if (current or False) != (value or False):
                changes[name] = value
        return changes

    def _om_kitchen_update_dish(self, dish, source, screen, shown, digits):
        """ :return: the card of the dish when something changed """
        vals = {}
        moved = max(dish.sent_quantity - source.sent, 0) if source.prep_line else 0
        if dish.done:
            # served: only a split takes it to another order
            if moved:
                vals['quantity'] = max(dish.quantity - moved, 0)
        else:
            delta = source.wanted - dish.quantity
            compared = float_compare(delta, 0, precision_digits=digits)
            if compared < 0:
                vals.update(quantity=source.wanted, cancelled=dish.cancelled + max(-delta - moved, 0))
            elif compared > 0:
                # a cancelled dish that is back, such as after a table was moved
                vals.update(quantity=source.wanted, cancelled=max(dish.cancelled - delta, 0))
        if dish.sent_quantity != source.sent:
            vals['sent_quantity'] = source.sent
        if source.line:
            texts = self._om_kitchen_dish_texts(source, screen, shown)
            changes = self._om_kitchen_changes(dish, texts)
            if not dish.done and {'note', 'customer_note', 'attributes'} & changes.keys():
                vals['highlight'] = True
            if changes.get('on_hold') is False:
                # the time of a course starts when it is fired
                vals.update(sent_date=fields.Datetime.now(), highlight=True)
            vals.update(changes)
        if not vals:
            return dish.ticket_id.browse()
        dish.write(vals)
        return dish.ticket_id if vals.keys() - {'sent_quantity'} else dish.ticket_id.browse()

    def _om_kitchen_new_dish(self, source, screen, shown, ticket, joined, dishes, origins, moved_dishes):
        Dish = self.env['om.pos.kitchen.line']
        origin = Dish
        if source.prep_line:
            old_uuid = origins.get(source.prep_line.uuid)
            if old_uuid:
                origin = Dish.search(
                    [('screen_id', '=', screen.id), ('source_key', '=', f'prep:{old_uuid}')], limit=1)
            for moved in moved_dishes if not origin else ():
                if moved[0].product_id == source.product and moved[1] >= source.wanted:
                    origin = moved[0]
                    moved[1] -= source.wanted
                    break
        vals = {
            'ticket_id': ticket.id,
            'screen_id': screen.id,
            'source_key': source.key,
            'sent_quantity': source.sent,
            'product_id': source.product.id,
            'quantity': source.wanted,
            'stage_id': screen.stage_ids[:1].id,
            'stage_date': fields.Datetime.now(),
            'highlight': joined,
            'name': source.product.name,
            'sequence': min(source.product.pos_categ_ids.mapped('sequence'), default=0),
            **self._om_kitchen_dish_texts(source, screen, shown),
        }
        if origin:
            # the same dish in another order or in a combo: nothing starts again
            vals.update({
                'stage_id': origin.stage_id.id, 'stage_date': origin.stage_date, 'done': origin.done,
                'sent_date': origin.sent_date, 'highlight': origin.highlight,
                'ready_date': origin.ready_date, 'ready_minutes': origin.ready_minutes, 'is_timed': origin.is_timed,
                'is_late': origin.is_late, 'stage_minutes': origin.stage_minutes,
            })
        return vals

    # ------------------------------------------------------------------
    # Texts, extended by the bridges
    # ------------------------------------------------------------------

    def _om_kitchen_waiter(self):
        self.ensure_one()
        if 'employee_id' in self._fields and self.employee_id:
            return self.employee_id.name
        return self.user_id.name

    def _om_kitchen_ticket_vals(self):
        self.ensure_one()
        return {
            'name': self.tracking_number or self.pos_reference or False,
            'config_id': self.config_id.id,
            'label': self.floating_order_name or self.partner_id.name or False,
            'waiter': self._om_kitchen_waiter() or False,
            'service': self.preset_id.name or False,
            'preset_time': self.preset_time,
            'note': note_text(self.internal_note) or False,
            'customer_note': note_text(self.general_customer_note) or False,
        }

    def _om_kitchen_dish_texts(self, source, screen, shown):
        line, product = source.line, source.product
        attributes = product.product_template_attribute_value_ids | source.attributes
        custom = {
            value.custom_product_template_attribute_value_id: value.custom_value
            for value in line.custom_attribute_value_ids if value.custom_value
        }
        categories = product.pos_categ_ids
        if shown is not None:
            categories = categories.filtered(lambda category: category.id in shown) or categories
        return {
            'name': product.name,
            'attributes': ", ".join(
                f'{value.name}: {custom[value]}' if value in custom else value.name for value in attributes) or False,
            'combo': line.combo_parent_id.product_id.name or False,
            'note': note_text(line.note) or False,
            'customer_note': note_text(line.customer_note) or False,
            'category_id': categories[:1].id,
            **self._om_kitchen_course_vals(line),
        }

    @api.model
    def _om_kitchen_course_vals(self, line):
        return {'course': False, 'course_sequence': 0, 'on_hold': False}

    # ------------------------------------------------------------------
    # State of the orders in the Point of Sale
    # ------------------------------------------------------------------

    def _om_kitchen_states(self):
        """ By order: how many dishes are in the kitchen, and how many of them are ready. """
        states = {order.id: {'open': 0, 'ready': 0} for order in self}
        for dish in self.env['om.pos.kitchen.line'].sudo().search(
                [('ticket_id.order_id', 'in', self.ids), ('is_open', '=', True), ('quantity', '>', 0)]):
            state = states[dish.ticket_id.order_id.id]
            state['open'] += dish.quantity
            if dish.stage_id.is_ready:
                state['ready'] += dish.quantity
        return states

    def _om_kitchen_notify_pos(self, ready_lines=None):
        """ Send the new state of the orders to their Points of Sale, and say which dishes are ready. """
        for config, orders in self.grouped('config_id').items():
            messages = []
            for ticket in (ready_lines.ticket_id if ready_lines else ()):
                if ticket.order_id in orders:
                    dishes = defaultdict(float)
                    for line in ready_lines.filtered(lambda line, ticket=ticket: line.ticket_id == ticket):
                        dishes[line.name] += line.quantity
                    messages.append({
                        'label': ticket._display_label(),
                        'screen': ticket.screen_id.name,
                        'dishes': [[quantity, name] for name, quantity in dishes.items()],
                    })
            config._notify('OM_KITCHEN_STATE', {'states': orders._om_kitchen_states(), 'messages': messages})
