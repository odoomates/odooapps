import hashlib
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools import SQL, is_html_empty

OPEN_PRODUCTION_STATES = ('confirmed', 'progress', 'to_close')
WORKING_LOSSES = ('productive', 'performance')
BOARD_LIMIT = 100


class OmMrpShopFloor(models.AbstractModel):
    """ The server side of the Shop Floor screen: the data of each screen, and one method per
    action of the operator. Everything runs with the rights of the user, and everything that
    changes an order goes through the methods of Manufacturing.

    A job is what the operator works on: a work order ('wo'), or a manufacturing order
    without work orders, or waiting to be closed ('mo'). """

    _name = 'om.mrp.shop.floor'
    _description = "Shop Floor"

    # ------------------------------------------------------------------
    # Live refresh
    # ------------------------------------------------------------------

    @api.model
    def _notify(self, workcenters):
        """ Tell the tablets that something changed, once per transaction. """
        precommit = self.env.cr.precommit
        if 'om_mrp_shop_floor.workcenters' not in precommit.data:
            precommit.data['om_mrp_shop_floor.workcenters'] = set()
            precommit.add(self._notify_flush)
        precommit.data['om_mrp_shop_floor.workcenters'].update(workcenters.ids)

    @api.model
    def _notify_flush(self):
        workcenter_ids = self.env.cr.precommit.data.pop('om_mrp_shop_floor.workcenters', set())
        group = self.env.ref('mrp.group_mrp_user', raise_if_not_found=False)
        if group:
            self.env['bus.bus']._sendone(group, 'om_mrp_shop_floor', {'workcenter_ids': sorted(workcenter_ids)})

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _check_rights(self):
        if not self.env.user.has_group('mrp.group_mrp_user'):
            raise AccessError(self.env._("The Shop Floor is for the users of Manufacturing."))

    @api.model
    def _company_domain(self):
        return Domain('company_id', 'in', self.env.companies.ids + [False])

    @api.model
    def _fmt(self, qty):
        return f'{qty or 0.0:.4f}'.rstrip('0').rstrip('.')

    @api.model
    def _get_job(self, kind, job_id):
        """ The work order (empty for a job without one) and the manufacturing order of a job. """
        self._check_rights()
        if kind == 'wo':
            workorder = self.env['mrp.workorder'].browse(job_id).exists()
            production = workorder.production_id
        else:
            workorder = self.env['mrp.workorder']
            production = self.env['mrp.production'].browse(job_id).exists()
        if not production:
            raise UserError(self.env._("This order does not exist anymore."))
        production.check_access('write')
        return workorder, production

    @api.model
    def _lock(self, production):
        """ One change at a time on an order. The row is rewritten, not only locked: a second
        tablet that waited here starts again on the new data instead of going on with the old. """
        self._touch_row(production)

    @api.model
    def _touch_row(self, record):
        # a conflict is expected here: the request is simply run again, nothing to log
        self.env.cr.execute(SQL(
            "UPDATE %s SET write_date = write_date WHERE id = %s", SQL.identifier(record._table), record.id,
        ), log_exceptions=False)

    @api.model
    def _lock_workcenter(self, workcenter):
        self._touch_row(workcenter)

    @api.model
    def _token(self, workorder, production):
        """ What the operator sees of the order: sent back with each change of quantity, so that a
        change made meanwhile on another tablet is not overwritten. """
        seen = [
            production.state, production.product_qty, production.qty_producing,
            sorted(production.lot_producing_ids.ids),
            workorder.state, workorder.qty_produced,
            sorted((line.id, line.quantity, line.picked, line.lot_id.id)
                   for line in production.move_raw_ids.move_line_ids),
            sorted((move.id, move.quantity, move.picked) for move in production.move_raw_ids),
        ]
        return hashlib.sha256(repr(seen).encode()).hexdigest()[:16]

    @api.model
    def _open_workorders(self, production):
        return production.workorder_ids.filtered(lambda wo: wo.state not in ('done', 'cancel'))

    @api.model
    def _is_last(self, workorder, production):
        """ Finishing this job leaves nothing else to do on the order. """
        return not self._open_workorders(production) - workorder

    # ------------------------------------------------------------------
    # Timers
    # ------------------------------------------------------------------

    @api.model
    def _running_timers(self, workorder):
        return workorder.time_ids.filtered(lambda log: not log.date_end and log.loss_type in WORKING_LOSSES)

    @api.model
    def _own_timers(self, workorder):
        return self._running_timers(workorder).filtered(lambda log: log.user_id == self.env.user)

    @api.model
    def _timer_name(self, timer):
        return timer.user_id.name or ''

    # ------------------------------------------------------------------
    # Work centres
    # ------------------------------------------------------------------

    @api.model
    def _orders_without_workorder_domain(self):
        return (Domain('state', 'in', OPEN_PRODUCTION_STATES) & Domain('workorder_ids', '=', False)
                & Domain('company_id', 'in', self.env.companies.ids))

    @api.model
    def _workcenter_data(self, workcenter):
        data = {
            'id': workcenter.id,
            'name': workcenter.name,
            'code': workcenter.code or '',
            'blocked': workcenter.working_state == 'blocked',
            'block': False,
        }
        if data['blocked']:
            log = self.env['mrp.workcenter.productivity'].search([
                ('workcenter_id', '=', workcenter.id), ('date_end', '=', False),
                ('loss_type', 'not in', WORKING_LOSSES)], limit=1)
            if log:
                data['block'] = {
                    'reason': log.loss_id.name,
                    'description': log.description or '',
                    'since': fields.Datetime.to_string(log.date_start),
                    'user': log.user_id.name or '',
                }
        return data

    @api.model
    def get_home(self):
        self._check_rights()
        workcenters = self.env['mrp.workcenter'].search(self._company_domain())
        counts = defaultdict(lambda: dict.fromkeys(('running', 'ready', 'waiting', 'late'), 0))
        for workorder in self.env['mrp.workorder'].search(self._open_workorder_domain()):
            count = counts[workorder.workcenter_id]
            count[{'progress': 'running', 'blocked': 'waiting'}.get(workorder.state, 'ready')] += 1
            count['late'] += self._is_late(workorder, workorder.production_id)
        return {
            'company': self.env.company.name,
            'workcenters': [{
                **self._workcenter_data(workcenter),
                **counts[workcenter],
            } for workcenter in workcenters],
            'without_workorder': self.env['mrp.production'].search_count(self._orders_without_workorder_domain()),
        }

    @api.model
    def get_settings(self):
        self._check_rights()
        return {
            'block_reasons': self.env['mrp.workcenter.productivity.loss'].search_read(
                [('manual', '=', True)], ['name'], load=None),
            'scrap_reasons': self.env['stock.scrap.reason.tag'].search_read(
                [], ['name'], limit=100, load=None),
        }

    # ------------------------------------------------------------------
    # Board
    # ------------------------------------------------------------------

    @api.model
    def _open_workorder_domain(self):
        return (Domain('company_id', 'in', self.env.companies.ids)
                & Domain('state', 'in', ('progress', 'ready', 'blocked'))
                & Domain('production_state', 'in', OPEN_PRODUCTION_STATES))

    @api.model
    def _search_domain(self, search, prefix=''):
        if not search:
            return Domain.TRUE
        return Domain(f'{prefix}name', 'ilike', search) | Domain(f'{prefix}product_id', 'ilike', search)

    @api.model
    def get_board(self, workcenter_id=False, search=''):
        """ The jobs of a work centre; without one, the orders that have no work order. """
        self._check_rights()
        search = (search or '').strip()
        workcenter = self.env['mrp.workcenter'].search(
            self._company_domain() & Domain('id', '=', workcenter_id)) if workcenter_id else self.env['mrp.workcenter']
        if workcenter_id and not workcenter:
            return {'workcenter': False, 'jobs': [], 'more': False}
        company = Domain('company_id', 'in', self.env.companies.ids)
        order = 'priority desc, date_start, id'
        if workcenter:
            workorders = self.env['mrp.workorder'].search(
                self._open_workorder_domain() & Domain('workcenter_id', '=', workcenter.id)
                & self._search_domain(search, 'production_id.'),
                limit=BOARD_LIMIT + 1)
            productions = self.env['mrp.production'].search(
                company & Domain('state', '=', 'to_close') & Domain('workorder_ids.workcenter_id', '=', workcenter.id)
                & self._search_domain(search), order=order, limit=BOARD_LIMIT)
            # all the work is done: the order waits where its last operation was
            productions = productions.filtered(lambda p: p.workorder_ids.filtered(
                lambda wo: wo.state == 'done').sorted(lambda wo: (wo.sequence, wo.id))[-1:].workcenter_id == workcenter)
        else:
            workorders = self.env['mrp.workorder']
            productions = self.env['mrp.production'].search(
                self._orders_without_workorder_domain() & self._search_domain(search),
                order=order, limit=BOARD_LIMIT + 1)
        jobs = [self._card(workorder, workorder.production_id) for workorder in workorders[:BOARD_LIMIT]]
        jobs += [self._card(workorders.browse(), production) for production in productions[:BOARD_LIMIT]]
        jobs.sort(key=lambda job: (-int(job['priority']), not job['late'], job['date'] or '9999', job['id']))
        return {
            'workcenter': self._workcenter_data(workcenter) if workcenter else False,
            'jobs': jobs,
            'more': len(workorders) > BOARD_LIMIT or len(productions) > BOARD_LIMIT,
        }

    @api.model
    def _job_status(self, workorder, production):
        if not workorder:
            if production.state == 'to_close':
                return 'to_close'
            return 'ready' if production.state == 'confirmed' else 'progress'
        if workorder.state == 'progress':
            return 'running' if self._running_timers(workorder) else 'paused'
        return 'waiting' if workorder.state == 'blocked' else workorder.state

    @api.model
    def _is_late(self, workorder, production):
        """ The deadline is over, or the work had to start on a day before today. """
        now = fields.Datetime.now()
        if production.date_deadline and production.date_deadline < now:
            return True
        if (workorder or production).state == 'progress':
            return False
        start = workorder.date_start or production.date_start
        return bool(start) and start.date() < now.date()

    @api.model
    def _card(self, workorder, production):
        timers = self._running_timers(workorder)
        job = workorder or production
        moves = self._job_moves(workorder, production)
        return {
            'kind': 'wo' if workorder else 'mo',
            'id': job.id,
            'name': workorder.name or '',
            'order': production.name,
            'product': production.product_id.display_name,
            'product_id': production.product_id.id,
            'image': f'/web/image/product.product/{production.product_id.id}/image_256'
                     if production.product_id.image_256 else '',
            'qty': workorder.qty_remaining if workorder else production.product_qty - production.qty_produced,
            'uom': production.uom_id.name,
            'status': self._job_status(workorder, production),
            'working': [self._timer_name(timer) for timer in timers],
            'mine': bool(self._own_timers(workorder)),
            'duration': workorder.get_duration() if workorder else 0.0,
            'expected': workorder.duration_expected,
            'late': self._is_late(workorder, production),
            'priority': production.priority or '0',
            'date': fields.Datetime.to_string(job.date_start) if job.date_start else '',
            'deadline': fields.Datetime.to_string(production.date_deadline) if production.date_deadline else '',
            'missing': any(self._move_missing(move) for move in moves),
        }

    # ------------------------------------------------------------------
    # Job
    # ------------------------------------------------------------------

    @api.model
    def _order_moves(self, production):
        """ Components without operation: they belong to the whole order and are consumed when it is closed. """
        return production.move_raw_ids.filtered(lambda m: not m.workorder_id and m.state not in ('done', 'cancel'))

    @api.model
    def _job_moves(self, workorder, production):
        if not workorder:
            return production.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        moves = workorder.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel') and not m.is_scrap)
        return moves | self._order_moves(production)

    @api.model
    def _move_planned(self, move):
        """ What the order needs of the component for the quantity being produced. """
        if move.raw_material_production_id.qty_producing:
            return move.should_consume_qty
        return move.product_uom_qty

    @api.model
    def _move_recorded(self, move):
        """ What the operator confirmed, in the unit of the component. """
        if not move.picked:
            return 0.0
        return move.uom_id.round(sum(
            line.uom_id._compute_quantity(line.quantity, move.uom_id, round=False)
            for line in move.move_line_ids if line.picked))

    @api.model
    def _move_on_hand(self, move):
        product = move.product_id.with_context(location=move.location_id.id)
        return product.uom_id._compute_quantity(product.qty_available, move.uom_id)

    @api.model
    def _move_missing(self, move):
        if move.picked or not move.product_id.is_storable:
            return False
        if move.uom_id.compare(self._move_on_hand(move), self._move_planned(move)) < 0:
            return True
        return not move.raw_material_production_id.qty_producing \
            and move.state in ('confirmed', 'waiting', 'partially_available')

    @api.model
    def _component_data(self, move, workorder):
        product = move.product_id
        tracked = product.tracking in ('lot', 'serial')
        return {
            'id': move.id,
            'product': product.display_name,
            'product_id': product.id,
            'tracking': product.tracking if tracked else 'none',
            'uom': move.uom_id.name,
            'planned': self._move_planned(move),
            'recorded': self._move_recorded(move),
            'picked': move.picked,
            'on_hand': self._move_on_hand(move) if product.is_storable else None,
            'missing': self._move_missing(move),
            'whole_order': bool(workorder) and not move.workorder_id,
            'lines': [{
                'id': line.id,
                'lot': line.lot_id.name or line.lot_name or '',
                'qty': line.quantity,
                'uom': line.uom_id.name,
                'picked': line.picked,
            } for line in move.move_line_ids.sorted(lambda ml: (not ml.picked, ml.id))] if tracked else [],
        }

    @api.model
    def _job_steps(self, workorder, production):
        """ The steps of the job. A bridge can add its own with a 'key': they are opened by `open_step`. """
        return [step._shop_floor_data() for step in workorder.om_step_ids]

    @api.model
    def _job_data(self, workorder, production):
        workcenter = workorder.workcenter_id
        tracking = production.product_id.tracking
        last = self._is_last(workorder, production)
        scraps = self.env['stock.move'].search([
            ('raw_material_production_id', '=', production.id), ('is_scrap', '=', True), ('state', '=', 'done')])
        previous = workorder.blocked_by_workorder_ids
        return {
            **self._card(workorder, production),
            'token': self._token(workorder, production),
            'workcenter': self._workcenter_data(workcenter) if workcenter else False,
            'continuous': bool(workorder) and production.bom_id.continuous,
            'planned_qty': workorder.qty_to_produce if workorder else production.product_qty,
            'qty_producing': production.qty_producing,
            'qty_produced': workorder.qty_produced,
            'qty_ready': workorder.qty_ready,
            'tracking': tracking if tracking in ('lot', 'serial') else 'none',
            'lots': [{'id': lot.id, 'name': lot.name} for lot in production.lot_producing_ids],
            'last': last,
            'previous': [{'name': wo.name, 'state': wo.state, 'qty': wo.qty_produced} for wo in previous],
            'components': [self._component_data(move, workorder) for move in self._job_moves(workorder, production)],
            'steps': self._job_steps(workorder, production),
            'instructions': '' if is_html_empty(workorder.om_instructions) else workorder.om_instructions,
            'bom_note': '' if is_html_empty(production.bom_id.note) else production.bom_id.note,
            'scraps': [{
                'id': move.id,
                'product': move.product_id.display_name,
                'qty': move.quantity,
                'uom': move.uom_id.name,
                'reason': ', '.join(move.scrap_reason_tag_ids.mapped('name')),
            } for move in scraps],
        }

    @api.model
    def get_job(self, kind, job_id):
        workorder, production = self._get_job(kind, job_id)
        if production.state not in OPEN_PRODUCTION_STATES or workorder.state in ('done', 'cancel'):
            return False
        return self._job_data(workorder, production)
