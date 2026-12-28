from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import float_compare, float_is_zero

from ..models.om_stock_negative import POLICIES


class OmStockNegativeCheck(models.TransientModel):
    """ Shown before a transfer or a batch is validated, with every product that is missing. """
    _name = 'om.stock.negative.check'
    _description = 'Not Enough Stock'

    picking_ids = fields.Many2many('stock.picking', string='Transfers', readonly=True)
    line_ids = fields.One2many('om.stock.negative.check.line', 'check_id')
    is_blocked = fields.Boolean(readonly=True)
    can_continue = fields.Boolean(compute='_compute_can_continue')
    has_alternative = fields.Boolean(compute='_compute_has_alternative')
    reason = fields.Char()

    @api.depends('is_blocked')
    @api.depends_context('uid')
    def _compute_can_continue(self):
        can_override = self.env['om.stock.negative']._can_override()
        for check in self:
            check.can_continue = not check.is_blocked or can_override

    @api.depends('line_ids.alternative_quant_ids')
    def _compute_has_alternative(self):
        for check in self:
            check.has_alternative = bool(check.line_ids.alternative_quant_ids)

    @api.model
    def _open(self, pickings, shortages):
        quants = self._get_alternative_quants(shortages)
        check = self.create({
            'picking_ids': [Command.set(pickings.ids)],
            'is_blocked': any(self._is_blocking(shortage) for shortage in shortages),
            'line_ids': [
                Command.create(self._prepare_line_vals(shortage, quants[shortage['key']])) for shortage in shortages
            ],
        })
        return {
            'name': self.env._("Not Enough Stock"),
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': check.id,
            'views': [(False, 'form')],
            'target': 'new',
            'context': dict(self.env.context),
        }

    @api.model
    def _is_blocking(self, shortage):
        return shortage['policy'] == 'block' and shortage['enforced']

    @api.model
    def _get_alternative_quants(self, shortages):
        """ Where else the missing products are, in the same company: same warehouse first. """
        products = self.env['product.product'].browse({shortage['product'].id for shortage in shortages})
        quants_by_product = defaultdict(list)
        for quant in self.env['stock.quant'].search([
            ('product_id', 'in', products.ids),
            ('location_id.usage', '=', 'internal'),
            ('company_id', 'in', [shortage['company'].id for shortage in shortages]),
            ('quantity', '>', 0),
        ]):
            rounding = quant.product_uom_id.rounding
            if float_compare(quant.quantity, quant.reserved_quantity, precision_rounding=rounding) > 0:
                quants_by_product[quant.product_id].append(quant)
        alternatives = {}
        for shortage in shortages:
            product_id, location_id, lot_id, lot_name, package_id, owner_id = shortage['key']
            warehouse = shortage['location'].warehouse_id
            found = [
                quant for quant in quants_by_product[shortage['product']]
                if quant.company_id == shortage['company']
                and quant.owner_id.id == owner_id
                and (quant.location_id.id, quant.lot_id.id, quant.package_id.id) != (location_id, lot_id, package_id)
                and (not (lot_id or lot_name) or quant.lot_id.id == lot_id and lot_id)
            ]
            found.sort(key=lambda quant, wh=warehouse: (
                quant.location_id.warehouse_id != wh, quant.reserved_quantity - quant.quantity))
            alternatives[shortage['key']] = self.env['stock.quant'].union(*found)
        return alternatives

    @api.model
    def _prepare_line_vals(self, shortage, quants):
        Negative = self.env['om.stock.negative']
        product_id, location_id, lot_id, lot_name, package_id, owner_id = shortage['key']
        uom = shortage['product'].uom_id
        places = [
            f"{quant.display_name}: {Negative._format_quantity(uom, quant.quantity - quant.reserved_quantity)}"
            for quant in quants[:5]
        ]
        if len(quants) > 5:
            places.append(self.env._("%s more", len(quants) - 5))
        return {
            'product_id': product_id,
            'location_id': location_id,
            'lot_id': lot_id,
            'lot_name': shortage['lot'].name or lot_name,
            'package_id': package_id,
            'owner_id': owner_id,
            'quantity_needed': shortage['needed'],
            'quantity_on_hand': shortage['on_hand'],
            'quantity_missing': shortage['missing'],
            'policy': 'block' if self._is_blocking(shortage) else 'warn',
            'policy_source': shortage['source'].sudo().display_name,
            'other_stock': '\n'.join(places),
            'alternative_quant_ids': [Command.set(quants.ids)],
        }

    # ------------------------------------------------------------------
    # Answers
    # ------------------------------------------------------------------

    def _get_pickings(self):
        self.ensure_one()
        return self.picking_ids.with_context(**self.env.context).filtered(lambda p: p.state not in ('done', 'cancel'))

    def action_continue(self):
        self.ensure_one()
        reason = (self.reason or '').strip()
        if self.is_blocked:
            if not self.env['om.stock.negative']._can_override():
                raise UserError(self.env._("You are not allowed to override negative stock."))
            if not reason:
                raise UserError(self.env._("Write the reason of the override."))
        return self._get_pickings().with_context(
            om_negative_confirmed=True, om_negative_reason=reason).button_validate()

    def action_validate_available(self):
        """ Keep only the quantities in stock: Odoo then proposes the backorder as usual. """
        self.ensure_one()
        pickings = self._get_pickings()
        for shortage in pickings._om_negative_shortages():
            self._take_out(shortage, shortage['missing'])
            self._unlink_empty(shortage)
        lines = pickings._om_negative_lines()
        to_do = lines.filtered(lambda line: not self._is_empty(line)).picking_id
        if not to_do:
            raise UserError(self.env._("Nothing can be validated: none of these products is in stock."))
        empty = pickings - to_do
        context = {'button_validate_picking_ids': to_do.ids}
        if 'batch_id' in empty._fields and empty.batch_id:
            context['pickings_to_detach'] = [*(self.env.context.get('pickings_to_detach') or []), *empty.ids]
        return to_do.with_context(**context).button_validate()

    def action_take_from(self):
        """ Take what is missing from the place chosen on each line. """
        self.ensure_one()
        chosen = {line._get_key(): line.quant_id for line in self.line_ids if line.quant_id}
        if not chosen:
            raise UserError(self.env._("Choose where to take the missing products from."))
        pickings = self._get_pickings()
        used = defaultdict(float)
        for shortage in pickings._om_negative_shortages():
            quant = chosen.get(shortage['key'])
            if not quant or quant.product_id != shortage['product']:
                continue
            free = quant.quantity - quant.reserved_quantity - used[quant]
            quantity = min(free, shortage['missing'])
            if float_compare(quantity, 0.0, precision_rounding=quant.product_uom_id.rounding) <= 0:
                continue
            used[quant] += quantity
            for line, uom_quantity in self._take_out(shortage, quantity):
                line.copy({
                    'quantity': uom_quantity,
                    'picked': line.picked,
                    'location_id': quant.location_id.id,
                    'lot_id': quant.lot_id.id,
                    'lot_name': quant.lot_id.name,
                    'package_id': quant.package_id.id,
                    'owner_id': quant.owner_id.id,
                    'package_level_id': False,
                    **({'result_package_id': False} if line.result_package_id == line.package_id else {}),
                })
            self._unlink_empty(shortage)
        return pickings.button_validate()

    @api.model
    def _take_out(self, shortage, quantity):
        """ Lower the lines of the shortage by the quantity, the last ones first.

        :return: list of (line, quantity taken out in the unit of the line)
        """
        uom = shortage['product'].uom_id
        taken_out = []
        for line in reversed(shortage['lines']):
            if float_compare(quantity, 0.0, precision_rounding=uom.rounding) <= 0:
                break
            taken = min(quantity, line.quantity_product_uom)
            quantity -= taken
            kept = uom._compute_quantity(line.quantity_product_uom - taken, line.product_uom_id, rounding_method='DOWN')
            taken_out.append((line, line.quantity - kept))
            line.quantity = kept
        return taken_out

    @api.model
    def _is_empty(self, line):
        return float_is_zero(line.quantity, precision_rounding=line.product_uom_id.rounding)

    @api.model
    def _unlink_empty(self, shortage):
        self.env['stock.move.line'].union(*shortage['lines']).filtered(self._is_empty).unlink()


class OmStockNegativeCheckLine(models.TransientModel):
    _name = 'om.stock.negative.check.line'
    _description = 'Missing Product'

    check_id = fields.Many2one('om.stock.negative.check', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', required=True, readonly=True)
    location_id = fields.Many2one('stock.location', 'From', readonly=True)
    lot_id = fields.Many2one('stock.lot', readonly=True)
    lot_name = fields.Char('Lot/Serial Number', readonly=True)
    package_id = fields.Many2one('stock.quant.package', readonly=True)
    owner_id = fields.Many2one('res.partner', readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    quantity_needed = fields.Float('Needed', digits='Product Unit of Measure', readonly=True)
    quantity_on_hand = fields.Float('On Hand', digits='Product Unit of Measure', readonly=True)
    quantity_missing = fields.Float('Missing', digits='Product Unit of Measure', readonly=True)
    policy = fields.Selection(POLICIES, readonly=True)
    policy_source = fields.Char('Policy From', readonly=True)
    other_stock = fields.Text(readonly=True)
    alternative_quant_ids = fields.Many2many('stock.quant', readonly=True)
    quant_id = fields.Many2one('stock.quant', 'Take From', domain="[('id', 'in', alternative_quant_ids)]")

    def _get_key(self):
        self.ensure_one()
        return (
            self.product_id.id, self.location_id.id, self.lot_id.id, '' if self.lot_id else self.lot_name or '',
            self.package_id.id, self.owner_id.id,
        )
