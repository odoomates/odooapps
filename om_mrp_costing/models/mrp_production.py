from collections import defaultdict

from odoo import fields, models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def action_confirm(self):
        drafts = self.filtered(lambda production: production.state == 'draft')
        res = super().action_confirm()
        planned = self.env['om.mrp.cost.plan'].sudo().search([('production_id', 'in', self.ids)]).production_id
        # an order set back to draft is planned again when it is confirmed
        (drafts | (self - planned)).filtered(
            lambda production: production.state in ('confirmed', 'progress', 'to_close'))._om_keep_cost_plan()
        return res

    def _split_productions(self, amounts=False, cancel_remaining_qty=False, set_consumed_qty=False):
        productions = super()._split_productions(
            amounts=amounts, cancel_remaining_qty=cancel_remaining_qty, set_consumed_qty=set_consumed_qty)
        # each order comes with its backorders after it: they follow the plan of the order they come from
        plans = {plan.production_id.id: plan for plan in self.env['om.mrp.cost.plan'].sudo().search(
            [('production_id', 'in', self.ids)])}
        origin = self.browse()
        for production in productions:
            if production in self:
                origin = production
            elif plans.get(origin.id):
                plans[origin.id].copy({'production_id': production.id})
        return productions

    def _om_has_cost_analysis(self):
        """A subcontracted order is left out: its components are at the subcontractor and its price is only known
        from the receipt."""
        self.ensure_one()
        return not self.bom_id or self.bom_id.type == 'normal'

    def _om_keep_cost_plan(self, basis='confirmed'):
        """Keep what the orders are planned to consume, with the costs and the rates of now."""
        Plan = self.env['om.mrp.cost.plan'].sudo()
        Plan.search([('production_id', 'in', self.ids)]).unlink()
        vals_list = []
        for production in self.sudo():
            production = production.with_company(production.company_id)
            if not production._om_has_cost_analysis():
                continue
            vals_list.append({
                'production_id': production.id,
                'basis': basis,
                'date': fields.Datetime.now(),
                'quantity': production.uom_id._compute_quantity(
                    production.product_qty, production.product_id.uom_id, round=False),
                'extra_cost': production.extra_cost,
                'line_ids': [fields.Command.create(vals) for vals in production._om_cost_plan_lines()],
            })
        return Plan.create(vals_list)

    def _om_cost_plan_lines(self):
        self.ensure_one()
        components = defaultdict(float)
        byproducts = defaultdict(lambda: {'quantity': 0.0, 'cost_share': 0.0})
        for move in self.move_raw_ids.filtered(lambda m: m.state != 'cancel'):
            components[move.product_id] += move.uom_id._compute_quantity(
                move.product_uom_qty, move.product_id.uom_id, round=False)
        for move in self.move_byproduct_ids.filtered(lambda m: m.state != 'cancel'):
            values = byproducts[move.product_id]
            values['quantity'] += move.uom_id._compute_quantity(
                move.product_uom_qty, move.product_id.uom_id, round=False)
            values['cost_share'] += move.cost_share
        lines = [{'kind': 'component', 'product_id': product.id, 'quantity': quantity,
                  'unit_cost': product.standard_price} for product, quantity in components.items()]
        lines += [{'kind': 'byproduct', 'product_id': product.id, **values} for product, values in byproducts.items()]
        for workorder in self.workorder_ids.filtered(lambda w: w.state != 'cancel'):
            workcenter, operation = workorder.workcenter_id, workorder.operation_id
            vals = {'kind': 'operation', 'operation_id': operation.id, 'workcenter_id': workcenter.id,
                    'name': workorder.name, 'minutes': workorder.duration_expected,
                    'unit_cost': workcenter.costs_hour}
            if operation and workcenter:
                capacity, setup, cleanup = workcenter._get_capacity(
                    self.product_id, self.uom_id, self.bom_id.product_qty or 1)
                vals.update({
                    'setup_minutes': setup + cleanup,
                    'cycle_minutes': operation.time_cycle * 100.0 / (workcenter.time_efficiency or 100.0),
                    'capacity': self.uom_id._compute_quantity(capacity, self.product_id.uom_id, round=False),
                })
            lines.append(vals)
        return lines

    def action_om_cost_analysis(self):
        """The cost report of this order."""
        self.ensure_one()
        action = self.env['ir.actions.client']._for_xml_id('om_mrp_costing.action_report_orders')
        day = fields.Date.to_string(fields.Datetime.context_timestamp(self, self.date_finished).date())
        action['context'] = {
            'om_report_model': 'om.mrp.cost.report.orders',
            'om_report_app': 'mrp_cost',
            'om_options': {'date_preset': 'custom', 'date_from': day, 'date_to': day, 'order_ids': self.ids,
                           'group_by': ['order']},
        }
        return action
