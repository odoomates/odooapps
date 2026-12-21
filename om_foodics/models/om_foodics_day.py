from odoo import api, fields, models
from odoo.tools import float_compare


class OmFoodicsDay(models.Model):
    """ The sales of one business day of one branch: Foodics against Odoo. """
    _name = 'om.foodics.day'
    _description = 'Foodics Business Day'
    _order = 'business_date desc, branch_id'
    _rec_name = 'business_date'

    backend_id = fields.Many2one('om.foodics.backend', string='Foodics Account', required=True, index=True,
                                 ondelete='cascade', readonly=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    branch_id = fields.Many2one('om.foodics.branch', required=True, index=True, ondelete='cascade',
                                readonly=True)
    business_date = fields.Date(required=True, readonly=True, index=True)
    foodics_count = fields.Integer(string='Foodics Orders', readonly=True)
    foodics_return_count = fields.Integer(string='Foodics Returns', readonly=True)
    foodics_total = fields.Monetary(readonly=True,
                                    help="Closed orders minus returns, as Foodics gives them.")
    skipped_count = fields.Integer(string='Skipped', readonly=True, help="Void, draft or open orders not imported.")
    odoo_count = fields.Integer(string='Odoo Orders', compute='_compute_odoo', store=True)
    odoo_total = fields.Monetary(string='Odoo Total', compute='_compute_odoo', store=True)
    difference = fields.Monetary(compute='_compute_odoo', store=True)
    state = fields.Selection([
        ('todo', 'To Import'),
        ('done', 'Equal'),
        ('diff', 'Difference'),
    ], compute='_compute_odoo', store=True, index=True)
    imported_on = fields.Datetime(readonly=True)

    _day_unique = models.Constraint(
        'unique (branch_id, business_date)',
        "One line per branch and business day.",
    )

    @api.depends('foodics_total', 'imported_on')
    def _compute_odoo(self):
        Order = self.env['om.foodics.order']
        for day in self:
            bindings = Order.search([('branch_id', '=', day.branch_id.id), ('business_date', '=', day.business_date)])
            orders = bindings.record_id
            day.odoo_count = len(bindings.filtered(lambda b: b.kind != 'return'))
            day.odoo_total = sum(orders.mapped('amount_total')) - sum(bindings.mapped('tip'))
            day.difference = day.foodics_total - day.odoo_total
            if not day.imported_on:
                day.state = 'todo'
            else:
                rounding = day.currency_id.rounding or 0.01
                day.state = 'done' if float_compare(day.difference, 0.0, precision_rounding=rounding) == 0 else 'diff'

    def action_refresh(self):
        self._compute_odoo()

    def action_resync(self):
        """ Import the day again: the orders missing in Odoo are added (in a new session when the day's
        session is closed); the imported ones are never imported twice. """
        for day in self:
            day.backend_id._fdk_enqueue_day(day.branch_id, day.business_date)
        return True

    def action_open_orders(self):
        self.ensure_one()
        orders = self.env['om.foodics.order'].search([
            ('branch_id', '=', self.branch_id.id), ('business_date', '=', self.business_date)]).record_id
        return {
            'type': 'ir.actions.act_window', 'res_model': 'pos.order', 'name': self.env._("Orders"),
            'view_mode': 'list,form', 'domain': [('id', 'in', orders.ids)],
        }
