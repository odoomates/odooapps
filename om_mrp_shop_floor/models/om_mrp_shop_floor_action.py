from odoo import Command, api, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

from .om_mrp_shop_floor import OPEN_PRODUCTION_STATES

WIZARDS = {
    'mrp.consumption.warning': 'consumption',
    'mrp.production.backorder': 'backorder',
}


class AskOperator(Exception):
    """ Closing the order needs an answer first: what was done so far is undone. """

    def __init__(self, question):
        super().__init__()
        self.question = question


class OmMrpShopFloor(models.AbstractModel):
    _inherit = 'om.mrp.shop.floor'

    # ------------------------------------------------------------------
    # One action of the operator
    # ------------------------------------------------------------------

    @api.model
    def _feedback(self, kind, message, **values):
        return {'type': kind, 'message': message, **values}

    @api.model
    def _run(self, kind, job_id, token, func):
        """ Run `func(workorder, production)` alone on the order. An error undoes the whole action
        and comes back as a message. `token`: see `_token`; False for actions that are safe on
        an order that changed meanwhile. """
        workorder, production = self._get_job(kind, job_id)
        self._lock(production)
        if production.state not in OPEN_PRODUCTION_STATES or workorder.state in ('done', 'cancel'):
            message = self.env._("%s is already finished.", workorder.name or production.name)
            return self._feedback('error', message, closed=True)
        if token and token != self._token(workorder, production):
            return self._feedback(
                'warning', self.env._("The order was just changed on another screen. Check it, then try again."),
                job=self._job_data(workorder, production))
        try:
            with self.env.cr.savepoint():
                result = func(workorder, production) or {}
        except AskOperator as ask:
            return {'type': 'ask', 'ask': ask.question}
        except UserError as error:
            result = self._feedback('error', str(error.args[0]) if error.args else str(error))
        if production.state in OPEN_PRODUCTION_STATES and workorder.state not in ('done', 'cancel'):
            result['job'] = self._job_data(workorder, production)
        else:
            result['closed'] = True
        return result

    # ------------------------------------------------------------------
    # Start, pause
    # ------------------------------------------------------------------

    @api.model
    def _check_can_start(self, workorder):
        workcenter = workorder.workcenter_id
        if workcenter.working_state == 'blocked':
            raise UserError(self.env._("%s is blocked. Unblock it before starting an order.", workcenter.name))
        if workorder.state == 'blocked':
            waiting = workorder.blocked_by_workorder_ids.filtered(lambda wo: wo.state not in ('done', 'cancel'))
            raise UserError(self.env._(
                "%(workorder)s waits for: %(previous)s.", workorder=workorder.name,
                previous=', '.join(waiting.mapped('name'))))

    @api.model
    def start(self, kind, job_id):
        def func(workorder, production):
            if not workorder:
                production.action_start()
                if production.uom_id.is_zero(production.qty_producing):
                    self._apply_qty(workorder, production, production.product_qty - production.qty_produced)
                return self._feedback('success', self.env._("%s started.", production.name))
            if self._own_timers(workorder):
                return self._feedback('info', self.env._("You are already working on this order."))
            self._lock_workcenter(workorder.workcenter_id)
            self._check_can_start(workorder)
            workorder.button_start()
            return self._feedback('success', self.env._("%s started.", workorder.name))
        return self._run(kind, job_id, False, func)

    @api.model
    def pause(self, kind, job_id, everyone=False):
        def func(workorder, production):
            if everyone:
                workorder.end_all()
                return self._feedback('success', self.env._("Work stopped for everyone."))
            if not self._own_timers(workorder):
                return self._feedback('info', self.env._("You are not working on this order."))
            workorder.button_pending()
            return self._feedback('success', self.env._("%s paused.", workorder.name))
        return self._run(kind, job_id, False, func)

    # ------------------------------------------------------------------
    # Quantity
    # ------------------------------------------------------------------

    @api.model
    def _check_started(self, workorder, production):
        if (workorder and workorder.state != 'progress') or (not workorder and production.state == 'confirmed'):
            raise UserError(self.env._("Start the order first."))

    @api.model
    def _apply_qty(self, workorder, production, qty):
        if workorder:
            workorder.qty_producing = qty
        else:
            production.qty_producing = qty
            production.set_qty_producing()

    @api.model
    def set_qty(self, kind, job_id, token, qty):
        """ The quantity made. With continuous production: the quantity to add to what is recorded. """
        def func(workorder, production):
            self._check_started(workorder, production)
            uom = production.uom_id
            value = uom.round(float(qty or 0.0))
            if uom.compare(value, 0.0) <= 0:
                raise UserError(self.env._(
                    "Enter a quantity above zero. To stop the order without producing, pause it."))
            if production.product_id.tracking == 'serial':
                if value != int(value):
                    raise UserError(self.env._("A product with serial numbers is made in whole units."))
                if production.lot_producing_ids and self._is_last(workorder, production):
                    raise UserError(self.env._("The quantity follows the serial numbers: add or remove one."))
            if workorder and production.bom_id.continuous:
                workorder.qty_produced += value
                total, planned = workorder.qty_produced, workorder.qty_to_produce
            else:
                self._apply_qty(workorder, production, value)
                total, planned = value, workorder.qty_to_produce if workorder else production.product_qty
            if uom.compare(total, planned) > 0:
                return self._feedback('warning', self.env._(
                    "%(qty)s recorded: more than the %(planned)s planned.",
                    qty=self._fmt(total), planned=self._fmt(planned)))
            return self._feedback('success', self.env._("Quantity: %s", self._fmt(total)))
        return self._run(kind, job_id, token, func)

    # ------------------------------------------------------------------
    # Components
    # ------------------------------------------------------------------

    @api.model
    def _get_move(self, workorder, production, move_id):
        move = self._job_moves(workorder, production).filtered(lambda m: m.id == move_id)
        if not move:
            raise UserError(self.env._("This component is not on the order anymore."))
        return move

    @api.model
    def set_component(self, kind, job_id, token, move_id, qty):
        """ The quantity used of a component without lots. """
        def func(workorder, production):
            self._check_started(workorder, production)
            move = self._get_move(workorder, production, move_id)
            value = move.uom_id.round(float(qty or 0.0))
            if value < 0:
                raise UserError(self.env._("Enter a quantity of zero or more."))
            if move.product_id.tracking in ('lot', 'serial'):
                raise UserError(self.env._("Scan the lots or serial numbers of %s.", move.product_id.display_name))
            move.quantity = value
            move.picked = True
            return self._feedback('success', self.env._(
                "%(product)s: %(qty)s %(uom)s used.", product=move.product_id.display_name,
                qty=self._fmt(value), uom=move.uom_id.name))
        return self._run(kind, job_id, token, func)

    @api.model
    def reset_component(self, kind, job_id, token, move_id):
        """ Back to the planned quantity, not confirmed yet. """
        def func(workorder, production):
            move = self._get_move(workorder, production, move_id)
            move.picked = False
            if move.product_id.tracking not in ('lot', 'serial') and production.qty_producing:
                move.quantity = move.should_consume_qty
            return self._feedback('info', self.env._("%s is to confirm again.", move.product_id.display_name))
        return self._run(kind, job_id, token, func)

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------

    @api.model
    def set_step(self, kind, job_id, step_id, value):
        def func(workorder, production):
            self._check_started(workorder, production)
            step = workorder.om_step_ids.filtered(lambda s: s.id == step_id)
            if not step:
                raise UserError(self.env._("This step is not on the order anymore."))
            step._record(value)
            return self._feedback('success' if step.is_done else 'info', step.name)
        return self._run(kind, job_id, False, func)

    @api.model
    def open_step(self, kind, job_id, key):
        """ The action behind a step added by a bridge. """
        self._get_job(kind, job_id)
        return False

    # ------------------------------------------------------------------
    # Scrap
    # ------------------------------------------------------------------

    @api.model
    def scrap(self, kind, job_id, move_id, qty, reason_ids=None, lot_name=False):
        """ Scrap a component of the order, as the Scrap button of the order does. """
        def func(workorder, production):
            component = self._get_move(workorder, production, move_id)
            product = component.product_id
            value = component.uom_id.round(float(qty or 0.0))
            if component.uom_id.compare(value, 0.0) <= 0:
                raise UserError(self.env._("Enter the quantity to scrap."))
            vals = {
                'product_id': product.id,
                'quantity': value,
                'uom_id': component.uom_id.id,
                'scrap_reason_tag_ids': [Command.set(reason_ids or [])],
            }
            if product.tracking in ('lot', 'serial'):
                if not lot_name:
                    raise UserError(self.env._("Which lot or serial number of %s is scrapped?", product.display_name))
                if product.tracking == 'serial' and value != 1:
                    raise UserError(self.env._("Scrap serial numbers one by one."))
                lot = self._find_lot(product, lot_name, production.company_id)
                if not lot:
                    raise UserError(self.env._(
                        "%(product)s has no lot %(lot)s.", product=product.display_name, lot=lot_name))
                vals['lot_ids'] = [Command.set(lot.ids)]
            context = {name: default for name, default in production.action_scrap()['context'].items()
                       if name.startswith('default_')}
            move = self.env['stock.move'].with_context(**context).create(vals)
            if isinstance(move.action_scrap(), dict):
                raise UserError(self.env._(
                    "There is less than %(qty)s %(uom)s of %(product)s in %(location)s.", qty=self._fmt(value),
                    uom=component.uom_id.name, product=product.display_name, location=move.location_id.display_name))
            return self._feedback('success', self.env._(
                "%(qty)s %(uom)s of %(product)s scrapped.", qty=self._fmt(value), uom=component.uom_id.name,
                product=product.display_name))
        return self._run(kind, job_id, False, func)

    # ------------------------------------------------------------------
    # Finish
    # ------------------------------------------------------------------

    @api.model
    def _check_component_lots(self, moves):
        """ Each lot must be known before the components are consumed: Manufacturing only says so
        when the order is closed, after the operator left. """
        for move in moves.filtered(lambda m: m.product_id.tracking in ('lot', 'serial')):
            lines = move.move_line_ids.filtered(lambda ml: not move.picked or ml.picked)
            known = sum(line.uom_id._compute_quantity(line.quantity, move.uom_id, round=False)
                        for line in lines if line.lot_id or line.lot_name)
            needed = self._move_recorded(move) if move.picked else self._move_planned(move)
            if move.uom_id.compare(known, needed) < 0:
                raise UserError(self.env._(
                    "Scan the lot or serial number of %(product)s: %(known)s of %(needed)s %(uom)s have one.",
                    product=move.product_id.display_name, known=self._fmt(known), needed=self._fmt(needed),
                    uom=move.uom_id.name))

    @api.model
    def _check_finished_lots(self, production):
        product = production.product_id
        if product.tracking not in ('lot', 'serial'):
            return
        lots = production.lot_producing_ids
        if not lots:
            raise UserError(self.env._(
                "Scan or generate the serial numbers of %s.", product.display_name) if product.tracking == 'serial'
                else self.env._("Scan or generate the lot of %s.", product.display_name))
        if product.tracking == 'serial' and production.uom_id.compare(len(lots), production.qty_producing) != 0:
            raise UserError(self.env._(
                "%(lots)s serial numbers for %(qty)s units: add or remove some.",
                lots=len(lots), qty=self._fmt(production.qty_producing)))

    @api.model
    def _drop_unconfirmed_lines(self, moves):
        """ Reserved lots the operator did not take, of a component confirmed in part: closing the order
        drops them without consuming them, so they must not count in its comparison with the plan. """
        moves.filtered('picked').move_line_ids.filtered(lambda ml: not ml.picked).unlink()

    @api.model
    def finish(self, kind, job_id, token, close=True, answers=None):
        """ Finish the job and, after the last one of the order, close the order. The questions of
        Manufacturing (consumption, backorder) come back to the operator as {'ask': ...}; the call is
        then made again with the `answers`, in the order of the questions. """
        def func(workorder, production):
            self._check_started(workorder, production)
            closing = close and self._is_last(workorder, production)
            moves = self._job_moves(workorder, production) if closing or not workorder else \
                self._job_moves(workorder, production).filtered('workorder_id')
            last_qty = 0.0
            if workorder and production.bom_id.continuous:
                # the components follow what this operation made
                last_qty = workorder.qty_produced or workorder.qty_remaining
                workorder.qty_producing = last_qty
            if closing:
                self._check_finished_lots(production)
            self._check_component_lots(moves)
            self._drop_unconfirmed_lines(moves)
            if workorder:
                workorder.button_finish()
            if not closing:
                return self._feedback('done', self.env._("%s finished.", workorder.name or production.name))
            return self._close(production, list(answers or []), last_qty)
        return self._run(kind, job_id, token, func)

    @api.model
    def _close(self, production, answers, last_qty=0.0):
        siblings = production.production_group_id.production_ids
        action = production.with_context(skip_redirection=True, last_qty_produced=last_qty).button_mark_done()
        while isinstance(action, dict) and action.get('res_model') in WIZARDS:
            action = self._answer_wizard(action, answers)
        if production.state != 'done':
            # something else holds the order: show it
            return self._feedback('warning', self.env._("%s is not closed yet.", production.name),
                                  action=action if isinstance(action, dict) else False)
        backorder = production.production_group_id.production_ids - siblings
        if backorder:
            message = self.env._(
                "%(order)s closed: %(qty)s made, %(left)s left in %(backorder)s.", order=production.name,
                qty=self._fmt(production.qty_produced), left=self._fmt(sum(backorder.mapped('product_qty'))),
                backorder=', '.join(backorder.mapped('name')))
        else:
            message = self.env._(
                "%(order)s closed: %(qty)s made.", order=production.name, qty=self._fmt(production.qty_produced))
        return self._feedback('done', message, done={
            'id': production.id,
            'name': production.name,
            'lots': len(production.lot_producing_ids),
        }, action=action if isinstance(action, dict) else False)

    @api.model
    def _answer_wizard(self, action, answers):
        """ Answer a question of Manufacturing with its own wizard, or ask the operator. """
        question = WIZARDS[action['res_model']]
        answer = answers.pop(0) if answers else False
        wizard = self.env[action['res_model']].with_context(**action['context']).create({})
        if question == 'consumption':
            if answer == 'keep':
                return wizard.action_confirm()
            if answer == 'planned':
                return wizard.action_set_qty()
            raise AskOperator({'question': question, 'lines': [{
                'id': line.id,
                'product': line.product_id.display_name,
                'used': line.product_consumed_qty_uom,
                'planned': line.product_expected_qty_uom,
                'uom': line.uom_id.name,
            } for line in wizard.mrp_consumption_warning_line_ids]})
        if answer == 'backorder':
            return wizard.action_backorder()
        if answer == 'close':
            return wizard.action_close_mo()
        production = wizard.mrp_production_ids[:1]
        raise AskOperator({
            'question': question,
            'made': production.qty_producing,
            'left': production._get_quantity_to_backorder(),
            'uom': production.uom_id.name,
        })

    # ------------------------------------------------------------------
    # Work centre
    # ------------------------------------------------------------------

    @api.model
    def _get_workcenter(self, workcenter_id):
        self._check_rights()
        workcenter = self.env['mrp.workcenter'].browse(workcenter_id).exists()
        workcenter.check_access('read')
        if not workcenter:
            raise UserError(self.env._("This work centre does not exist anymore."))
        self._lock_workcenter(workcenter)
        return workcenter

    @api.model
    def _prepare_block_vals(self, workcenter, loss, description):
        return {
            'workcenter_id': workcenter.id,
            'loss_id': loss.id,
            'description': (description or '').strip(),
            'company_id': (workcenter.company_id or self.env.company).id,
        }

    @api.model
    def block(self, workcenter_id, loss_id, description=''):
        workcenter = self._get_workcenter(workcenter_id)
        if workcenter.working_state == 'blocked':
            return self._feedback('info', self.env._("%s is already blocked.", workcenter.name))
        loss = self.env['mrp.workcenter.productivity.loss'].browse(loss_id or []).exists()
        if not loss.manual:
            return self._feedback('error', self.env._("Choose the reason of the block."))
        self.env['mrp.workcenter.productivity'].create(
            self._prepare_block_vals(workcenter, loss, description)).button_block()
        return self._feedback('warning', self.env._(
            "%(workcenter)s blocked: %(reason)s.", workcenter=workcenter.name, reason=loss.name))

    @api.model
    def unblock(self, workcenter_id):
        workcenter = self._get_workcenter(workcenter_id)
        if workcenter.working_state != 'blocked':
            return self._feedback('info', self.env._("%s is not blocked.", workcenter.name))
        workcenter.unblock()
        return self._feedback('success', self.env._("%s is free again.", workcenter.name))

    # ------------------------------------------------------------------
    # Printing
    # ------------------------------------------------------------------

    @api.model
    def print_report(self, kind, job_id, what):
        workorder, production = self._get_job(kind, job_id)
        if what == 'workorder' and workorder:
            return self.env.ref('mrp.action_report_workorder').report_action(workorder.ids, config=False)
        if what == 'order':
            return self.env.ref('mrp.action_report_production_order').report_action(production.ids, config=False)
        if what == 'lots':
            if not production.lot_producing_ids:
                raise UserError(self.env._("The order has no lot or serial number yet."))
            return self.env['lot.label.layout']._process_lot_labels(production.lot_producing_ids, '4x12')
        if production.state != 'done':
            raise UserError(self.env._("The product labels are printed once the order is closed."))
        return self.env['mrp.finished.product.label.layout']._process_finished_product_labels(production, 'pdf')

    @api.model
    def _find_lot(self, product, name, company):
        return self.env['stock.lot'].search(
            Domain('name', '=', (name or '').strip()) & Domain('product_id', '=', product.id)
            & Domain('company_id', 'in', [False, company.id]), limit=1)

    # ------------------------------------------------------------------
    # Lots of the components
    # ------------------------------------------------------------------

    @api.model
    def add_component_lot(self, kind, job_id, move_id, lot_name):
        def func(workorder, production):
            self._check_started(workorder, production)
            return self._take_lot(self._get_move(workorder, production, move_id), lot_name)
        return self._run(kind, job_id, False, func)

    @api.model
    def _lot_quants(self, move, lot):
        """ Where the lot is, in the place the components are taken from. """
        return self.env['stock.quant'].search([
            ('product_id', '=', move.product_id.id), ('lot_id', '=', lot.id), ('quantity', '>', 0),
            ('location_id', 'child_of', move.location_id.id)], order='quantity desc, id')

    @api.model
    def _take_lot(self, move, lot_name):
        """ The operator takes this lot: it replaces the lots reserved and not taken yet. """
        product = move.product_id
        production = move.raw_material_production_id
        name = (lot_name or '').strip()
        lot = self._find_lot(product, name, production.company_id)
        can_create = production.picking_type_id.use_create_components_lots
        is_new = not lot
        if is_new:
            if not name or not can_create:
                raise UserError(self.env._(
                    "%(product)s has no lot or serial number %(lot)s.", product=product.display_name, lot=name))
            lot = self.env['stock.lot'].create({
                'name': name, 'product_id': product.id, 'company_id': production.company_id.id})
        quants = self._lot_quants(move, lot)
        if product.is_storable and not quants and not can_create:
            raise UserError(self.env._(
                "%(lot)s of %(product)s is not in stock in %(location)s.", lot=lot.name, product=product.display_name,
                location=move.location_id.display_name))
        taken = move.move_line_ids.filtered(lambda ml: ml.picked and ml.lot_id == lot)
        if product.tracking == 'serial':
            if taken:
                raise UserError(self.env._("The serial number %s is already on the order.", lot.name))
            qty = product.uom_id._compute_quantity(1.0, move.uom_id, round=False)
        else:
            qty = self._move_planned(move) - self._move_recorded(move)
            if move.uom_id.compare(qty, 0.0) <= 0:
                raise UserError(self.env._(
                    "Everything planned of %s is recorded. To use more, change the quantity of a lot.",
                    product.display_name))
            in_stock = product.uom_id._compute_quantity(sum(quants.mapped('quantity')), move.uom_id)
            if quants:
                left = in_stock - sum(ml.uom_id._compute_quantity(ml.quantity, move.uom_id) for ml in taken)
                if move.uom_id.compare(left, 0.0) <= 0:
                    raise UserError(self.env._("The lot %s is used up: scan another one.", lot.name))
                qty = min(qty, left)
        self._release_lines(move, qty, lot)
        self._add_lot_line(move, lot, qty, quants[:1].location_id or move.location_id)
        if is_new:
            return self._feedback('warning', self.env._(
                "%(lot)s is a new lot of %(product)s. Remove it if this is a mistake.",
                lot=lot.name, product=product.display_name))
        return self._feedback('success', self.env._(
            "%(product)s: %(lot)s, %(done)s of %(planned)s %(uom)s.", product=product.display_name, lot=lot.name,
            done=self._fmt(self._move_recorded(move)), planned=self._fmt(self._move_planned(move)),
            uom=move.uom_id.name))

    @api.model
    def _release_lines(self, move, qty, lot):
        """ Take `qty` (unit of the move) off the lines reserved and not taken, the same lot first. """
        waiting = move.move_line_ids.filtered(lambda ml: not ml.picked)
        for line in waiting.sorted(lambda ml: (ml.lot_id != lot, bool(ml.lot_id), -ml.id)):
            if move.uom_id.compare(qty, 0.0) <= 0:
                break
            line_qty = line.uom_id._compute_quantity(line.quantity, move.uom_id, round=False)
            if move.uom_id.compare(line_qty, qty) <= 0:
                line.unlink()
            else:
                line.quantity = move.uom_id._compute_quantity(line_qty - qty, line.uom_id)
            qty -= line_qty

    @api.model
    def _add_lot_line(self, move, lot, qty, location):
        line = move.move_line_ids.filtered(
            lambda ml: ml.picked and ml.lot_id == lot and ml.location_id == location
            and ml.product_id.tracking == 'lot')[:1]
        if line:
            line.quantity += move.uom_id._compute_quantity(qty, line.uom_id)
            return
        uom = move.product_id.uom_id if move.product_id.tracking == 'serial' else move.uom_id
        self.env['stock.move.line'].create({
            **move._prepare_move_line_vals(),
            'lot_id': lot.id,
            'location_id': location.id,
            'uom_id': uom.id,
            'quantity': move.uom_id._compute_quantity(qty, uom),
            'picked': True,
        })

    @api.model
    def set_lot_qty(self, kind, job_id, token, line_id, qty):
        """ The quantity used of a lot; zero takes the lot off the order. """
        def func(workorder, production):
            self._check_started(workorder, production)
            line = self._job_moves(workorder, production).move_line_ids.filtered(lambda ml: ml.id == line_id)
            if not line:
                raise UserError(self.env._("This lot is not on the order anymore."))
            value = line.uom_id.round(float(qty or 0.0))
            name = line.lot_id.name or line.lot_name or ''
            if value < 0 or (line.product_id.tracking == 'serial' and value not in (0, 1)):
                raise UserError(self.env._("Enter a valid quantity."))
            if not value:
                line.unlink()
                return self._feedback('info', self.env._("%s removed.", name))
            if value > line.quantity and line.product_id.is_storable and line.lot_id \
                    and not production.picking_type_id.use_create_components_lots:
                in_stock = line.product_id.uom_id._compute_quantity(
                    sum(self._lot_quants(line.move_id, line.lot_id).mapped('quantity')), line.uom_id)
                if line.uom_id.compare(value, in_stock) > 0:
                    raise UserError(self.env._(
                        "Only %(qty)s %(uom)s of the lot %(lot)s are in stock.", qty=self._fmt(in_stock),
                        uom=line.uom_id.name, lot=name))
            line.write({'quantity': value, 'picked': True})
            return self._feedback('success', self.env._(
                "%(lot)s: %(qty)s %(uom)s used.", lot=name, qty=self._fmt(value), uom=line.uom_id.name))
        return self._run(kind, job_id, token, func)

    # ------------------------------------------------------------------
    # Lots of the finished product
    # ------------------------------------------------------------------

    @api.model
    def _target_serials(self, workorder, production):
        """ The number of serial numbers the job can take. """
        return int(workorder.qty_to_produce if workorder else production.product_qty)

    @api.model
    def _apply_finished_serials(self, workorder, production):
        """ One serial number is one unit: the quantity follows them. """
        qty = len(production.lot_producing_ids) or self._target_serials(workorder, production)
        self._apply_qty(workorder, production, qty)

    @api.model
    def add_finished_lot(self, kind, job_id, lot_name):
        """ The lot or serial number read on, or given to, the finished product. """
        def func(workorder, production):
            self._check_started(workorder, production)
            return self._add_finished_lot(workorder, production, lot_name)
        return self._run(kind, job_id, False, func)

    @api.model
    def _add_finished_lot(self, workorder, production, lot_name):
        product = production.product_id
        name = (lot_name or '').strip()
        if not name:
            raise UserError(self.env._("Enter the lot or serial number."))
        lot = self._find_lot(product, name, production.company_id)
        if product.tracking == 'serial':
            if lot in production.lot_producing_ids and lot:
                raise UserError(self.env._("The serial number %s is already on the order.", name))
            if len(production.lot_producing_ids) >= self._target_serials(workorder, production):
                raise UserError(self.env._("The order has all its serial numbers."))
            if lot and production._are_finished_serials_already_produced(lot):
                raise UserError(self.env._("The serial number %s was already produced.", name))
            lot = lot or self.env['stock.lot'].create({
                'name': name, 'product_id': product.id, 'company_id': production.company_id.id})
            production.lot_producing_ids = [Command.link(lot.id)]
            self._apply_finished_serials(workorder, production)
            return self._feedback('success', self.env._(
                "Serial number %(lot)s, %(count)s of %(total)s.", lot=name, count=len(production.lot_producing_ids),
                total=self._target_serials(workorder, production)))
        lot = lot or self.env['stock.lot'].create({
            'name': name, 'product_id': product.id, 'company_id': production.company_id.id})
        production.lot_producing_ids = [Command.set(lot.ids)]
        return self._feedback('success', self.env._("Lot %s", name))

    @api.model
    def generate_finished_lots(self, kind, job_id):
        """ New numbers from the sequence, as Manufacturing gives them when an order is closed without. """
        def func(workorder, production):
            self._check_started(workorder, production)
            if production.product_id.tracking == 'serial':
                if production.lot_producing_ids:
                    count = self._target_serials(workorder, production) - len(production.lot_producing_ids)
                else:
                    count = int(production.qty_producing) or self._target_serials(workorder, production)
                if count <= 0:
                    raise UserError(self.env._("The order has all its serial numbers."))
                for _index in range(count):
                    production.lot_producing_ids = [Command.create(production._prepare_stock_lot_values())]
                self._apply_finished_serials(workorder, production)
            else:
                production.lot_producing_ids = [
                    Command.clear(), Command.create(production._prepare_stock_lot_values())]
            names = production.lot_producing_ids.mapped('name')
            return self._feedback('success', ', '.join(names[:5]) + ('...' if len(names) > 5 else ''))
        return self._run(kind, job_id, False, func)

    @api.model
    def remove_finished_lot(self, kind, job_id, lot_id):
        def func(workorder, production):
            lot = production.lot_producing_ids.filtered(lambda lot: lot.id == lot_id)
            production.lot_producing_ids = [Command.unlink(lot.id)] if lot else []
            if production.product_id.tracking == 'serial':
                self._apply_finished_serials(workorder, production)
            return self._feedback('info', self.env._("%s removed.", lot.name or ''))
        return self._run(kind, job_id, False, func)

    # ------------------------------------------------------------------
    # Scanning
    # ------------------------------------------------------------------

    @api.model
    def scan(self, barcode, kind=False, job_id=False, target=False):
        """ What a barcode does. On a job (`kind`, `job_id`): its components and lots, `target` being
        what the operator was asked for: 'finished' or the id of a component. Everywhere: open a work
        order, a manufacturing order or a work centre. """
        self._check_rights()
        barcode = (barcode or '').strip()
        if not barcode:
            return self._feedback('error', self.env._("Nothing was read."))
        if target and job_id:
            if target == 'finished':
                return self.add_finished_lot(kind, job_id, self._scan_parts(barcode)['lot'] or barcode)
            return self.add_component_lot(kind, job_id, target, self._scan_parts(barcode)['lot'] or barcode)
        opened = self._scan_open(barcode)
        if opened:
            return opened
        if job_id:
            return self._run(kind, job_id, False, lambda workorder, production: self._scan_component(
                workorder, production, barcode))
        return self._feedback('error', self.env._(
            "No work order, manufacturing order or work centre has the barcode %s.", barcode))

    @api.model
    def _scan_open(self, barcode):
        company = Domain('company_id', 'in', self.env.companies.ids)
        workorder = self.env['mrp.workorder'].search(company & Domain('barcode', '=', barcode), limit=1)
        if workorder:
            return self._open_workorder(workorder)
        production = self.env['mrp.production'].search(company & Domain('name', '=', barcode), limit=1)
        if production:
            workorders = self._open_workorders(production).sorted(
                lambda wo: (wo.state != 'progress', wo.state != 'ready', wo.sequence, wo.id))
            if workorders:
                return self._open_workorder(workorders[0])
            if production.state not in OPEN_PRODUCTION_STATES:
                return self._feedback('error', self.env._(
                    "%(order)s is %(state)s.", order=production.name,
                    state=dict(production._fields['state']._description_selection(self.env))[production.state]))
            return {'type': 'open', 'open': {'kind': 'mo', 'id': production.id}}
        workcenter = self.env['mrp.workcenter'].search(
            self._company_domain() & (Domain('barcode', '=', barcode) | Domain('code', '=', barcode)), limit=1)
        if workcenter:
            return {'type': 'open', 'workcenter_id': workcenter.id}
        return False

    @api.model
    def _open_workorder(self, workorder):
        if workorder.state in ('done', 'cancel') or workorder.production_state not in OPEN_PRODUCTION_STATES:
            return self._feedback('error', self.env._(
                "%(workorder)s of %(order)s is %(state)s.",
                workorder=workorder.name, order=workorder.production_id.name,
                state=dict(workorder._fields['state']._description_selection(self.env))[workorder.state]))
        return {'type': 'open', 'open': {'kind': 'wo', 'id': workorder.id}, 'workcenter_id': workorder.workcenter_id.id}

    @api.model
    def _scan_parts(self, barcode):
        """ Product barcode and lot of a GS1 label; nothing for any other barcode. """
        parts = {'product': '', 'lot': ''}
        nomenclature = self.env.company.nomenclature_id
        if not nomenclature.is_gs1_nomenclature:
            return parts
        try:
            decoded = nomenclature.gs1_decompose_extended(barcode) or []
        except (UserError, ValidationError, ValueError):
            return parts
        for part in decoded:
            if part['type'] == 'product':
                parts['product'] = str(part['value'])
            elif part['type'] == 'lot':
                parts['lot'] = part['value']
        return parts

    @api.model
    def _scan_component(self, workorder, production, barcode):
        self._check_started(workorder, production)
        moves = self._job_moves(workorder, production)
        parts = self._scan_parts(barcode)
        code = parts['product'].lstrip('0')

        def has_barcode(product):
            codes = [product.barcode, *product.product_uom_ids.mapped('barcode')]
            return barcode in codes or (code and code in [(value or '').lstrip('0') for value in codes]) \
                or barcode == product.default_code

        found = moves.filtered(lambda m: has_barcode(m.product_id))
        move = found.filtered(lambda m: not m.picked)[:1] or found[:1]
        if move:
            product = move.product_id
            if product.tracking in ('lot', 'serial'):
                if parts['lot']:
                    return self._take_lot(move, parts['lot'])
                return self._feedback(
                    'info', self.env._("Scan the lot or serial number of %s.", product.display_name), target=move.id)
            if move.picked:
                return self._feedback('info', self.env._(
                    "%(product)s is already confirmed: %(qty)s %(uom)s. Tap it to change the quantity.",
                    product=product.display_name, qty=self._fmt(self._move_recorded(move)), uom=move.uom_id.name))
            move.quantity = self._move_planned(move)
            move.picked = True
            return self._feedback('success', self.env._(
                "%(product)s: %(qty)s %(uom)s used.", product=product.display_name,
                qty=self._fmt(self._move_recorded(move)), uom=move.uom_id.name))
        tracked = moves.filtered(lambda m: m.product_id.tracking in ('lot', 'serial'))
        lot_name = parts['lot'] or barcode
        with_lot = tracked.filtered(lambda m: self._find_lot(m.product_id, lot_name, production.company_id))
        if len(with_lot.product_id) > 1:
            raise UserError(self.env._("Several components have the lot %s: scan the component first.", barcode))
        if with_lot:
            return self._take_lot(with_lot.sorted(
                lambda m: m.uom_id.compare(self._move_recorded(m), self._move_planned(m)) >= 0)[0], lot_name)
        if has_barcode(production.product_id) and production.product_id.tracking in ('lot', 'serial'):
            if parts['lot']:
                return self._add_finished_lot(workorder, production, parts['lot'])
            return self._feedback(
                'info', self.env._("Scan the lot or serial number of %s.", production.product_id.display_name),
                target='finished')
        raise UserError(self.env._("%s is not on this order.", barcode))
