from odoo import api, fields, models


class OmMaintenancePlan(models.Model):
    _inherit = 'om.maintenance.plan'

    parts_location_id = fields.Many2one(
        'stock.location', string="Take Parts From", check_company=True, domain="[('usage', '=', 'internal')]",
        help="Empty: the stock of the warehouse of the company.")


class OmMaintenancePlanPart(models.Model):
    _inherit = 'om.maintenance.plan.part'

    name = fields.Char(compute='_compute_name', store=True, readonly=False, precompute=True)
    quantity = fields.Float(digits='Product Unit')
    product_id = fields.Many2one('product.product', domain="[('type', '=', 'consu')]",
                                 index='btree_not_null', ondelete='restrict')
    uom_id = fields.Many2one('uom.uom', string="Product Unit", compute='_compute_uom_id', store=True, readonly=False,
                             precompute=True)

    @api.depends('product_id')
    def _compute_name(self):
        for part in self:
            part.name = part.product_id.display_name or part.name

    @api.depends('product_id')
    def _compute_uom_id(self):
        for part in self:
            part.uom_id = part.product_id.uom_id

    def _request_values(self):
        values = super()._request_values()
        for part, vals in zip(self, values, strict=True):
            vals.update({'product_id': part.product_id.id, 'uom_id': part.uom_id.id})
        return values


class OmMaintenancePlanLine(models.Model):
    _inherit = 'om.maintenance.plan.line'

    def _request_values(self):
        values = super()._request_values()
        if self.plan_id.parts_location_id:
            values['parts_location_id'] = self.plan_id.parts_location_id.id
        return values
