from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round

from .om_cost_sheet import COST_TYPES


class OmCostSheetLine(models.Model):
    _name = 'om.cost.sheet.line'
    _description = "Cost Sheet Line"
    _order = 'sheet_id, sequence, id'
    _check_company_auto = True

    sheet_id = fields.Many2one('om.cost.sheet', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='sheet_id.company_id', store=True)
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one('product.product', check_company=True)
    name = fields.Char(
        string="Description", compute='_compute_name', store=True, readonly=False, precompute=True, required=True)
    cost_type = fields.Selection(
        COST_TYPES, string="Type", compute='_compute_cost_type', store=True, readonly=False, precompute=True,
        required=True)
    basis = fields.Selection([
        ('unit', "Per Unit"),
        ('job', "Per Job"),
        ('batch', "Per Batch"),
    ], default='unit', required=True,
        help="Per Unit: the quantity for each unit made.\n"
             "Per Job: once, whatever the quantity made, as a setup or a transport.\n"
             "Per Batch: for each batch started, as a printed sheet with 8 cards or an oven of 50 pieces.")
    batch_size = fields.Float(default=1.0, digits=0, help="How many units one batch gives.")
    quantity = fields.Float(default=1.0, required=True, digits=0, help="Per unit, per job or per batch.")
    wastage = fields.Float(string="Wastage (%)", help="Added to the quantity: 5% on 100 is 105.")
    product_uom_id = fields.Many2one(
        'uom.uom', string="Unit", compute='_compute_product_uom_id', store=True, readonly=False, precompute=True,
        required=True)
    cost_unit = fields.Float(
        string="Unit Cost", compute='_compute_cost_unit', store=True, readonly=False, precompute=True,
        digits='Product Price')
    total_quantity = fields.Float(compute='_compute_subtotal', store=True, digits='Product Unit')
    subtotal = fields.Monetary(string="Cost", compute='_compute_subtotal', store=True)

    _check_values = models.Constraint(
        'CHECK(quantity >= 0 AND wastage >= 0 AND batch_size > 0)',
        "The quantity and the wastage of a cost cannot be negative, and a batch gives at least something.")

    @api.depends('product_id')
    def _compute_name(self):
        for line in self:
            line.name = line.product_id.display_name if line.product_id else line.name

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        for line in self:
            line.product_uom_id = line.product_id.uom_id or line.product_uom_id or unit

    @api.depends('product_id')
    def _compute_cost_type(self):
        for line in self:
            product = line.product_id
            if not product:
                line.cost_type = line.cost_type or 'material'
            elif product.type != 'service':
                line.cost_type = 'material'
            else:
                line.cost_type = 'labour' if line._to_hours(1.0, product.uom_id) else 'other'

    @api.depends('product_id', 'product_uom_id')
    def _compute_cost_unit(self):
        for line in self:
            cost = line._get_current_cost()
            line.cost_unit = line.cost_unit if cost is None else cost

    def _get_product_cost(self):
        self.ensure_one()
        product = self.product_id.with_company(self.company_id or self.sheet_id.company_id or self.env.company)
        return product.uom_id._compute_price(product.standard_price, self.product_uom_id or product.uom_id)

    def _get_current_cost(self):
        """ :return: the cost of the product now, None for what was entered by hand """
        self.ensure_one()
        return self._get_product_cost() if self.product_id else None

    @api.depends(
        'quantity', 'basis', 'batch_size', 'wastage', 'cost_unit', 'sheet_id.quantity', 'sheet_id.company_id')
    def _compute_subtotal(self):
        for line in self:
            line.total_quantity = line._quantity_at(line.sheet_id.quantity)
            line.subtotal = line._amount_at(line.sheet_id.quantity)

    def _quantity_at(self, quantity):
        """ :return: what is needed to make `quantity` units, with the wastage """
        self.ensure_one()
        if self.basis == 'unit':
            times = quantity
        elif self.basis == 'batch':
            times = float_round(quantity / (self.batch_size or 1.0), precision_digits=0, rounding_method='UP')
        else:
            times = 1.0
        return self.quantity * times * (1 + self.wastage / 100)

    def _amount_at(self, quantity):
        currency = self.currency_id or self.env.company.currency_id
        return currency.round(self._quantity_at(quantity) * self.cost_unit)

    def _to_hours(self, quantity, uom):
        """ :return: `quantity` in hours, 0 when `uom` is not a unit of time """
        hour = self.env.ref('uom.product_uom_hour', raise_if_not_found=False)
        if not hour or not uom or not uom._has_common_reference(hour):
            return 0.0
        return uom._compute_quantity(quantity, hour, round=False)

    def _hours_at(self, quantity):
        return self._to_hours(self._quantity_at(quantity), self.product_uom_id)

    def _cost_keys(self):
        """ :return: the totals of the sheet this line counts in, next to the direct cost """
        self.ensure_one()
        return [self.cost_type or 'other']

    @api.constrains('product_id', 'product_uom_id')
    def _check_product_uom_id(self):
        for line in self:
            if line.product_id and not line.product_uom_id._has_common_reference(line.product_id.uom_id):
                raise ValidationError(self.env._(
                    "The cost of %(product)s is per %(unit)s: %(other)s cannot be converted.",
                    product=line.product_id.display_name, unit=line.product_id.uom_id.name,
                    other=line.product_uom_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.sheet_id._check_open()
        return lines

    def copy_data(self, default=None):
        """ The description stays as it is, without the "(copy)" of a duplicate """
        vals_list = super().copy_data(default)
        if 'name' not in (default or {}):
            for record, vals in zip(self, vals_list, strict=True):
                vals['name'] = record.name
        return vals_list

    def write(self, vals):
        self.sheet_id._check_open()
        res = super().write(vals)
        if 'sheet_id' in vals:
            self.sheet_id._check_open()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        self.sheet_id._check_open()
