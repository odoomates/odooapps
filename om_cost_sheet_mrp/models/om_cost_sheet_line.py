from odoo import api, fields, models


class OmCostSheetLine(models.Model):
    _inherit = 'om.cost.sheet.line'

    workcenter_id = fields.Many2one(
        'mrp.workcenter', string="Work Center", check_company=True, index='btree_not_null',
        help="The operation of this line in the bill of materials made from the cost sheet.")
    from_bom = fields.Boolean(readonly=True, help="Replaced when the bill of materials is loaded again.")

    @api.onchange('workcenter_id')
    def _onchange_workcenter_id(self):
        workcenter = self.workcenter_id
        if workcenter and not self.product_id:
            self.name = self.name or workcenter.name
            self.product_uom_id = self.env.ref('uom.product_uom_hour')
            self.cost_unit = workcenter.costs_hour
            if self.cost_type not in ('labour', 'machine'):
                self.cost_type = 'machine'

    def _get_current_cost(self):
        """ :return: the cost of the work center or the product now, None for what was entered by hand """
        if self.workcenter_id and not self.product_id:
            hour = self.env.ref('uom.product_uom_hour')
            if self.product_uom_id._has_common_reference(hour):
                return hour._compute_price(self.workcenter_id.costs_hour, self.product_uom_id)
        return super()._get_current_cost()

    def _cost_keys(self):
        return super()._cost_keys() + (['bom'] if self.from_bom else [])
