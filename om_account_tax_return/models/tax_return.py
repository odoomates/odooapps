from odoo import api, fields, models


class OmTaxReturn(models.Model):
    """A tax return of any country, from the tax report of its localization: the boxes of the report, their
    adjustments, the checks of the period and the filing."""
    _name = 'om.tax.return'
    _inherit = ['om.tax.return.mixin']
    _description = 'Tax Return'

    _om_line_model = 'om.tax.return.line'
    _om_adjustment_model = 'om.tax.return.adjustment'
    _om_check_model = 'om.tax.return.check'

    report_id = fields.Many2one(
        'account.report', string='Tax Report', required=True, tracking=True,
        default=lambda self: self._om_default_report(self.env.company),
        domain="[('root_report_id', '=', generic_tax_report_id), ('line_ids', '!=', False)]",
        help="The tax report of the localization whose lines are the boxes of the return.")
    generic_tax_report_id = fields.Many2one('account.report', compute='_compute_generic_tax_report_id')
    line_ids = fields.One2many('om.tax.return.line', 'return_id', string='Boxes')
    adjustment_ids = fields.One2many('om.tax.return.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.tax.return.check', 'return_id', string='Checks')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    adjustment_count = fields.Integer(compute='_compute_adjustment_count')
    tax_due = fields.Monetary(
        string='Tax Due', compute='_compute_tax_due', store=True,
        help="The last box of the return with a tax figure: positive when tax is due, negative for a credit.")

    def _compute_generic_tax_report_id(self):
        generic = self.env.ref('account.generic_tax_report', raise_if_not_found=False)
        for record in self:
            record.generic_tax_report_id = generic

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.depends('adjustment_ids')
    def _compute_adjustment_count(self):
        for record in self:
            record.adjustment_count = len(record.adjustment_ids)

    @api.depends('line_ids.tax', 'line_ids.base', 'line_ids.sequence')
    def _compute_tax_due(self):
        for record in self:
            line = record._om_result_line()
            record.tax_due = (line.tax if line.has_tax else line.base) if line else 0.0

    @api.onchange('company_id')
    def _onchange_company_id(self):
        if self.company_id and self.state == 'draft' and not self.line_ids:
            self.report_id = self._om_default_report(self.company_id)

    def _om_report(self):
        self.ensure_one()
        return self.report_id

    def _om_overlap_domain(self):
        return [('report_id', '=', self.report_id.id)]

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_account_tax_return.action_report_tax_return').report_action(self)


class OmTaxReturnLine(models.Model):
    _name = 'om.tax.return.line'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Tax Return Box'

    return_id = fields.Many2one('om.tax.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')


class OmTaxReturnAdjustment(models.Model):
    _name = 'om.tax.return.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Tax Return Adjustment'

    return_id = fields.Many2one('om.tax.return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one(
        'om.tax.return.line', string='Box', required=True, ondelete='cascade',
        domain="[('return_id', '=', return_id), ('is_input', '=', True)]")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmTaxReturnCheck(models.Model):
    _name = 'om.tax.return.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Tax Return Check'

    return_id = fields.Many2one('om.tax.return', string='Return', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')
