from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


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

    def _om_manage_carryovers(self):
        """Whether the return manages automatic carryovers."""
        self.ensure_one()
        return False

    def _om_publish_carryovers(self):
        """Publish the filed figures, including zero, for the following period."""
        self.ensure_one()
        External = self.env['account.report.external.value']
        overrides = {}
        for line in self.line_ids.filtered('is_input'):
            for column, expression in self._om_line_expressions(line.report_line_id).items():
                overrides[expression.id] = line[column]
        evaluator = self._om_evaluator(overrides)
        for expression in self.report_id.line_ids.expression_ids.filtered(
                lambda expr: expr.label.startswith('_carryover_')):
            target = expression._get_carryover_target_expression({})
            if target.engine != 'external':
                raise UserError(self.env._('A carryover target must be an external expression.'))
            domain = [('om_tax_return_id', '=', self.id),
                      ('target_report_expression_id', '=', target.id)]
            existing = External.search(domain)
            if len(existing) > 1:
                raise UserError(self.env._('Duplicate generated carryover values.'))
            effective_date = self.date_to + timedelta(days=1)
            conflict = External.search_count([
                ('company_id', '=', self.company_id.id),
                ('target_report_expression_id', '=', target.id),
                ('date', '=', effective_date), ('id', 'not in', existing.ids)], limit=1)
            if conflict:
                raise UserError(self.env._(
                    'An external carryover already exists for the next period. Review it first.'
                ))
            vals = {'name': self.name, 'company_id': self.company_id.id,
                    'date': effective_date, 'target_report_expression_id': target.id,
                    'value': evaluator.value(expression) or 0.0,
                    'om_tax_return_id': self.id}
            if existing:
                existing.sudo().write(vals)
            else:
                External.sudo().create(vals)

    closing_move_ids = fields.One2many('account.move', 'om_tax_return_id', string='Tax Closing Entries')
    closing_move_count = fields.Integer(compute='_compute_closing_move_count')

    @api.depends('closing_move_ids')
    def _compute_closing_move_count(self):
        for record in self:
            record.closing_move_count = len(record.closing_move_ids)

    def action_open_closing_moves(self):
        self.ensure_one()
        moves = self.closing_move_ids
        action = {'type': 'ir.actions.act_window', 'name': self.env._('Tax Closing Entries'),
                  'res_model': 'account.move', 'view_mode': 'list,form',
                  'domain': [('id', 'in', moves.ids)]}
        if len(moves) == 1:
            action.update(view_mode='form', res_id=moves.id)
        return action

    def action_close_taxes(self):
        action = super().action_close_taxes()
        action['context']['om_tax_return_id'] = self.id
        return action

    def _om_previous_draft(self):
        self.ensure_one()
        return self.search([('company_id', '=', self.company_id.id),
                            ('report_id', '=', self.report_id.id),
                            ('date_to', '<', self.date_from),
                            ('state', '=', 'draft')], order='date_to desc', limit=1)

    def _om_check_values(self):
        checks = super()._om_check_values()
        if not self._om_manage_carryovers():
            return checks
        previous = self._om_previous_draft()
        if previous:
            checks.append({'severity': 'error', 'code': 'previous_return_draft',
                           'message': self.env._('File the previous return first: %s', previous.name),
                           'move_id': False, 'partner_id': False})
        return checks

    def action_file(self):
        for record in self.filtered(lambda rec: rec.state == 'draft'):
            if not record._om_manage_carryovers():
                continue
            previous = record._om_previous_draft()
            if previous:
                raise UserError(self.env._('File the previous return first: %s', previous.name))

        drafts = self.filtered(lambda record: record.state == 'draft')
        result = super().action_file()
        for record in drafts.filtered(lambda record: record.state == 'filed'):
            if record._om_manage_carryovers():
                record._om_publish_carryovers()
        return result

    def action_draft(self):
        managed = self.filtered(
            lambda record: record._om_manage_carryovers())
        for record in managed.filtered(lambda record: record.state == 'filed'):
            if self.search_count([
                    ('company_id', '=', record.company_id.id),
                    ('report_id', '=', record.report_id.id),
                    ('date_from', '>', record.date_to), ('state', '=', 'filed')], limit=1):
                raise UserError(self.env._('Reset the later filed returns first.'))
        result = super().action_draft()
        self.env['account.report.external.value'].search([
            ('om_tax_return_id', 'in', managed.ids)]).unlink()
        return result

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


class AccountReportExternalValue(models.Model):
    _inherit = 'account.report.external.value'

    @api.model
    def _om_external_domain(self, domain, expression, company, date_from):
        domain = super()._om_external_domain(
            domain, expression, company, date_from)
        if not expression.label.startswith('_applied_carryover_'):
            return domain

        report = expression.report_line_id.report_id
        tax_return = self.env['om.tax.return'].new({
            'company_id': company.id,
            'report_id': report.id,
            'date_from': date_from,
        })

        if not tax_return._om_manage_carryovers():
            return domain

        return Domain(domain) & (
            Domain('om_tax_return_id', '=', False)
            | Domain('date', '=', date_from)
        )

    om_tax_return_id = fields.Many2one('om.tax.return', index=True, copy=False, ondelete='cascade')


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_tax_return_id = fields.Many2one('om.tax.return', index=True, copy=False,
                                      ondelete='set null', check_company=True)
