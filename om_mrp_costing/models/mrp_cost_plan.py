from odoo import fields, models
from odoo.tools import float_round


class OmMrpCostPlan(models.Model):
    """What a manufacturing order was planned to cost, kept when it is confirmed.

    An order keeps no price of its components and no rate of its work centers, and its demand, its operations and
    its bill of materials may change later. The plan is a copy of them of its own: nothing that changes later
    changes it, and keeping it changes nothing on the order.
    """
    _name = 'om.mrp.cost.plan'
    _description = 'Planned Manufacturing Cost'
    _rec_name = 'production_id'

    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', required=True, index=True,
                                    ondelete='cascade')
    company_id = fields.Many2one(related='production_id.company_id', store=True, index=True)
    basis = fields.Selection([
        ('confirmed', "Kept at confirmation"),
        ('installed', "Kept when the app was installed"),
    ], required=True, default='confirmed')
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    quantity = fields.Float(help="The quantity the plan is for, in the unit of the product.")
    extra_cost = fields.Float(help="The extra cost per unit produced.")
    line_ids = fields.One2many('om.mrp.cost.plan.line', 'plan_id', string='Lines', copy=True)

    _production_uniq = models.Constraint('unique(production_id)', 'A manufacturing order has one plan.')


class OmMrpCostPlanLine(models.Model):
    _name = 'om.mrp.cost.plan.line'
    _description = 'Planned Manufacturing Cost Line'
    _rec_name = 'plan_id'

    plan_id = fields.Many2one('om.mrp.cost.plan', required=True, index=True, ondelete='cascade')
    kind = fields.Selection([
        ('component', "Component"),
        ('operation', "Operation"),
        ('byproduct', "By-product"),
    ], required=True)
    product_id = fields.Many2one('product.product', ondelete='cascade', index='btree_not_null')
    operation_id = fields.Many2one('mrp.routing.workcenter', ondelete='set null', index='btree_not_null')
    workcenter_id = fields.Many2one('mrp.workcenter', ondelete='set null', index='btree_not_null')
    name = fields.Char(help="The name of the work order.")
    quantity = fields.Float(help="In the unit of the product.")
    unit_cost = fields.Float(help="Per unit of the product, or per hour of the work center.")
    cost_share = fields.Float()
    minutes = fields.Float(help="The expected duration of the operation for the planned quantity.")
    setup_minutes = fields.Float(help="The part of the duration that does not depend on the quantity.")
    cycle_minutes = fields.Float(help="The duration of one cycle.")
    capacity = fields.Float(help="The quantity made in one cycle, in the unit of the product.")

    def _om_minutes_for(self, quantity, planned_quantity):
        """The planned minutes to make ``quantity``: the setup once and as many cycles as it takes. An expected
        duration typed on the order keeps its proportion to the computed one."""
        self.ensure_one()
        if quantity <= 0 or planned_quantity <= 0:
            return 0.0
        if quantity == planned_quantity:
            return self.minutes

        def computed(made):
            cycles = float_round(made / self.capacity, precision_digits=0, rounding_method='UP')
            return self.setup_minutes + cycles * self.cycle_minutes

        planned = computed(planned_quantity) if self.capacity > 0 else 0.0
        if planned <= 0:
            return self.minutes * quantity / planned_quantity
        return self.minutes * computed(quantity) / planned
