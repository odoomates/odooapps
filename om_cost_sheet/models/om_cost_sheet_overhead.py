from odoo import api, fields, models


class OmCostSheetOverhead(models.Model):
    _name = 'om.cost.sheet.overhead'
    _description = "Cost Sheet Overhead"
    _order = 'sheet_id, sequence, id'

    sheet_id = fields.Many2one('om.cost.sheet', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='sheet_id.company_id', store=True)
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Description", required=True)
    method = fields.Selection([
        ('percent', "Percentage"),
        ('labour_hour', "Per Labour Hour"),
        ('machine_hour', "Per Machine Hour"),
        ('unit', "Per Unit"),
        ('fixed', "Fixed Amount"),
    ], string="Calculation", default='percent', required=True,
        help="The hours are those of the labour or machine lines in a unit of time.")
    base = fields.Selection([
        ('direct', "Direct Cost"),
        ('material', "Material"),
        ('labour', "Labour"),
        ('machine', "Machine"),
        ('subcontract', "Subcontracting"),
        ('total', "Direct Cost and Overheads Above"),
    ], string="Percentage Of", default='direct', required=True)
    rate = fields.Float(digits='Product Price', help="A percentage or an amount.")
    amount = fields.Monetary(compute='_compute_amount')

    @api.depends(
        'sequence', 'method', 'base', 'rate', 'sheet_id.quantity', 'sheet_id.line_ids.subtotal',
        'sheet_id.line_ids.cost_type', 'sheet_id.line_ids.product_uom_id', 'sheet_id.overhead_ids.sequence',
        'sheet_id.overhead_ids.method', 'sheet_id.overhead_ids.base', 'sheet_id.overhead_ids.rate')
    def _compute_amount(self):
        self.amount = 0.0
        for sheet in self.sheet_id:
            for overhead, amount in sheet._costs_at(sheet.quantity)['overheads'].items():
                overhead.amount = amount

    def _amount_for(self, costs, quantity):
        """ :param costs: the totals so far, see `_costs_at` of the sheet """
        self.ensure_one()
        if self.method == 'percent':
            base = costs['direct'] + costs['overhead'] if self.base == 'total' else costs[self.base]
            return base * self.rate / 100
        if self.method in ('labour_hour', 'machine_hour'):
            return costs[f'{self.method}s'] * self.rate
        return self.rate * (quantity if self.method == 'unit' else 1.0)

    @api.model_create_multi
    def create(self, vals_list):
        overheads = super().create(vals_list)
        overheads.sheet_id._check_open()
        return overheads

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
