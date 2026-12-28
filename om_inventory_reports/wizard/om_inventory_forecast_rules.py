from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class OmInventoryForecastRules(models.TransientModel):
    """The old and the new minimum and maximum of the reordering rules, before they are set."""
    _name = 'om.inventory.forecast.rules'
    _description = 'Set Reordering Rules from the Forecast'

    line_ids = fields.One2many('om.inventory.forecast.rules.line', 'wizard_id', string="Reordering Rules")
    formula = fields.Text(readonly=True)
    has_new = fields.Boolean(compute='_compute_counts')
    selected_count = fields.Integer(compute='_compute_counts')
    trigger = fields.Selection(
        [('manual', 'Manual: ordered by a person from the Replenishment screen'),
         ('auto', 'Auto: ordered by the scheduler')],
        string="Trigger of New Rules", default='manual', required=True)

    @api.depends('line_ids.selected', 'line_ids.orderpoint_id')
    def _compute_counts(self):
        for wizard in self:
            selected = wizard.line_ids.filtered('selected')
            wizard.selected_count = len(selected)
            wizard.has_new = any(not line.orderpoint_id for line in selected)

    @api.model
    def _om_differs(self, uom, quantity, other):
        return float_compare(quantity, other, precision_rounding=uom.rounding) != 0

    @api.model
    def _om_open(self, rows, formulas):
        """The dialog for the rows of the demand forecast whose rule would change."""
        rules = self.env['stock.warehouse.orderpoint']
        rules.check_access('create')
        rules.check_access('write')
        report = self.env['om.inventory.report.forecast']
        # nothing to set without a warehouse, or without a past to forecast from
        rows = [row for row in rows if row['warehouse_id'] and row['used_periods']]
        warehouses = {w.id: w for w in self.env['stock.warehouse'].browse({row['warehouse_id'] for row in rows})}
        products = {p.id: p for p in self.env['product.product'].browse({row['product_id'] for row in rows})}
        # the rules as they are now: the rows may be a moment old
        rules_by_key = report._om_rules_by_key({(row['product_id'], row['warehouse_id']) for row in rows})
        lines = []
        for row in rows:
            all_rules = rules_by_key[row['product_id'], row['warehouse_id']]
            rule = report._om_main_rule(all_rules, warehouses[row['warehouse_id']])
            others = (all_rules - rule).filtered('active')
            uom = products[row['product_id']].uom_id
            if rule.active and not (self._om_differs(uom, rule.product_min_qty, row['new_min'])
                                    or self._om_differs(uom, rule.product_max_qty, row['new_max'])):
                continue
            if not rule and not row['new_max']:
                continue
            if rule and not rule.active:
                note = self.env._("Archived rule: it would be used again")
            elif others:
                note = self.env._("The warehouse also has a rule on %s", ', '.join(
                    others.location_id.mapped('complete_name')))
            elif row['short']:
                note = self.env._("Short history")
            else:
                note = False
            lines.append({
                'product_id': row['product_id'],
                'warehouse_id': row['warehouse_id'],
                'orderpoint_id': rule.id,
                # what may not be meant to change is left for the user to tick
                'selected': not note,
                'old_min': rule.product_min_qty,
                'old_max': rule.product_max_qty,
                'new_min': row['new_min'],
                'new_max': row['new_max'],
                'note': note,
            })
        if not lines:
            raise UserError(self.env._("The reordering rules of these products already are at the suggested "
                                       "quantities, or there is no past demand to suggest any."))
        wizard = self.create({
            'formula': '\n'.join(formulas),
            'line_ids': [fields.Command.create(line) for line in lines],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Set Reordering Rules"),
            'res_model': self._name,
            'res_id': wizard.id,
            'views': [(False, 'form')],
            'target': 'new',
        }

    def _om_check_unchanged(self, lines):
        """The old quantities the user was shown are still those of the rules."""
        no_rule = self.env['stock.warehouse.orderpoint']
        existing = {
            (rule.product_id, rule.location_id): rule
            for rule in no_rule.with_context(active_test=False).search([
                ('product_id', 'in', lines.product_id.ids),
                ('location_id', 'in', lines.warehouse_id.lot_stock_id.ids),
            ])
        }
        for line in lines:
            rule = existing.get((line.product_id, line.warehouse_id.lot_stock_id), no_rule)
            if rule != line.orderpoint_id or (rule and (
                    self._om_differs(line.uom_id, rule.product_min_qty, line.old_min)
                    or self._om_differs(line.uom_id, rule.product_max_qty, line.old_max))):
                raise UserError(self.env._(
                    "The reordering rule of %s changed since this window was opened. Close it and open it again.",
                    line.product_id.display_name))

    def action_apply(self):
        self.ensure_one()
        lines = self.line_ids.filtered('selected')
        if not lines:
            raise UserError(self.env._("Select the reordering rules to set."))
        self._om_check_unchanged(lines)
        to_create = []
        for line in lines:
            if line.new_min > line.new_max or line.new_min < 0:
                raise UserError(self.env._(
                    "The new minimum of %s must be between zero and its new maximum.", line.product_id.display_name))
            quantities = {'product_min_qty': line.new_min, 'product_max_qty': line.new_max}
            if not line.orderpoint_id:
                to_create.append({
                    **quantities,
                    'product_id': line.product_id.id,
                    'warehouse_id': line.warehouse_id.id,
                    'location_id': line.warehouse_id.lot_stock_id.id,
                    'company_id': line.warehouse_id.company_id.id,
                    'trigger': self.trigger,
                })
            elif line.orderpoint_id.active:
                line.orderpoint_id.write(quantities)
            else:
                line.orderpoint_id.write({**quantities, 'active': True})
        self.env['stock.warehouse.orderpoint'].create(to_create)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': self.env._("Reordering rules: %(changed)s changed, %(created)s created.",
                                      changed=len(lines) - len(to_create), created=len(to_create)),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class OmInventoryForecastRulesLine(models.TransientModel):
    _name = 'om.inventory.forecast.rules.line'
    _description = 'Reordering Rule to Set from the Forecast'

    wizard_id = fields.Many2one('om.inventory.forecast.rules', required=True, ondelete='cascade', index=True)
    selected = fields.Boolean("Set")
    product_id = fields.Many2one('product.product', required=True, readonly=True, ondelete='cascade')
    warehouse_id = fields.Many2one('stock.warehouse', required=True, readonly=True, ondelete='cascade')
    orderpoint_id = fields.Many2one('stock.warehouse.orderpoint', "Current Rule", readonly=True, ondelete='cascade')
    uom_id = fields.Many2one(related='product_id.uom_id')
    old_min = fields.Float("Minimum Now", digits='Product Unit of Measure', readonly=True)
    old_max = fields.Float("Maximum Now", digits='Product Unit of Measure', readonly=True)
    new_min = fields.Float("New Minimum", digits='Product Unit of Measure')
    new_max = fields.Float("New Maximum", digits='Product Unit of Measure')
    note = fields.Char("Remark", readonly=True)
