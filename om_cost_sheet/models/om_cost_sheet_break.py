from odoo import api, fields, models


class OmCostSheetBreak(models.Model):
    _name = 'om.cost.sheet.break'
    _description = "Cost Sheet Quantity Break"
    _order = 'sheet_id, quantity, id'

    sheet_id = fields.Many2one('om.cost.sheet', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='sheet_id.company_id', store=True)
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    quantity = fields.Float(required=True, digits='Product Unit')
    amount_cost = fields.Monetary(string="Total Cost", compute='_compute_cost', store=True)
    unit_cost = fields.Float(string="Cost per Unit", compute='_compute_cost', store=True, digits='Product Price')
    price_fixed = fields.Float(
        string="Fixed Price per Unit", digits='Product Price', help="Empty takes the fixed price of the cost sheet.")
    price_unit = fields.Float(
        string="Price per Unit", compute='_compute_price_unit', store=True, digits='Product Price')
    amount_price = fields.Monetary(string="Total Price", compute='_compute_margin', store=True)
    margin = fields.Monetary(compute='_compute_margin', store=True)
    margin_percent = fields.Float(string="Margin (%)", compute='_compute_margin', store=True)

    _check_quantity = models.Constraint('CHECK(quantity > 0)', "The quantity of a quantity break must be positive.")

    @api.depends('quantity')
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.quantity:g} {line.sheet_id.product_uom_id.name or ''}".strip()

    @api.depends(
        'quantity', 'sheet_id.amount_cost', 'sheet_id.line_ids.subtotal', 'sheet_id.line_ids.basis',
        'sheet_id.line_ids.quantity', 'sheet_id.line_ids.batch_size', 'sheet_id.line_ids.wastage',
        'sheet_id.line_ids.cost_unit', 'sheet_id.line_ids.cost_type', 'sheet_id.line_ids.product_uom_id',
        'sheet_id.overhead_ids.sequence', 'sheet_id.overhead_ids.method', 'sheet_id.overhead_ids.base',
        'sheet_id.overhead_ids.rate')
    def _compute_cost(self):
        for line in self:
            line.amount_cost = line.sheet_id._costs_at(line.quantity)['cost'] if line.quantity else 0.0
            line.unit_cost = line.amount_cost / line.quantity if line.quantity else 0.0

    @api.depends(
        'amount_cost', 'quantity', 'price_fixed', 'sheet_id.price_method', 'sheet_id.price_rate',
        'sheet_id.price_fixed')
    def _compute_price_unit(self):
        for line in self:
            line.price_unit = line.sheet_id._price_for(
                line.amount_cost / line.quantity if line.quantity else 0.0,
                line.price_fixed or line.sheet_id.price_fixed)

    @api.depends('price_unit', 'quantity', 'amount_cost')
    def _compute_margin(self):
        for line in self:
            line.amount_price = line.price_unit * line.quantity
            line.margin = line.amount_price - line.amount_cost
            line.margin_percent = line.margin / line.amount_price * 100 if line.amount_price else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        breaks = super().create(vals_list)
        breaks.sheet_id._check_open()
        return breaks

    def write(self, vals):
        self.sheet_id._check_open()
        res = super().write(vals)
        if 'sheet_id' in vals:
            self.sheet_id._check_open()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_locked(self):
        self.sheet_id._check_open()
