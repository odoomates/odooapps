from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .wht_common import CATEGORIES


class SaWhtAnnual(models.Model):
    _name = 'om.l10n.sa.wht.annual'
    _description = 'Saudi Annual WHT Statement'
    _inherit = ['mail.thread', 'om.l10n.sa.wht.mixin']
    _order = 'year desc, id desc'
    _check_company_auto = True

    _year_uniq = models.Constraint(
        'UNIQUE(company_id, year)', "There is already an annual WHT statement of this company for this year.")

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)], tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(required=True, default=lambda self: fields.Date.context_today(self).year - 1)
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    entity_type = fields.Selection(
        [('company', 'Company'), ('partnership', 'Partnership')], string='Filer', default='company', required=True,
        help="The statement is due 120 days after the end of the year, 60 days for a partnership.")
    date_due = fields.Date(string='Due Date', compute='_compute_dates', store=True)
    state = fields.Selection([('draft', 'Draft'), ('filed', 'Filed')], default='draft', required=True,
                             tracking=True)
    zatca_reference = fields.Char(string='ZATCA Reference', tracking=True, copy=False)
    filing_date = fields.Date(string='Filing Date', tracking=True, copy=False)
    line_ids = fields.One2many('om.l10n.sa.wht.annual.line', 'annual_id', string='Payees')
    compute_date = fields.Datetime(string='Computed On', readonly=True, copy=False)
    base_total = fields.Monetary(string='Amount Paid', compute='_compute_totals', store=True)
    tax_total = fields.Monetary(string='Tax Withheld', compute='_compute_totals', store=True)
    monthly_tax_total = fields.Monetary(string='Monthly Returns', compute='_compute_totals', store=True)
    missing_months = fields.Char(compute='_compute_missing_months',
                                 help="Months with withholding and no filed monthly return.")

    @api.depends('year', 'entity_type')
    def _compute_dates(self):
        for record in self:
            if not record.year:
                record.date_from = record.date_to = record.date_due = False
                continue
            record.date_from = date(record.year, 1, 1)
            record.date_to = date(record.year, 12, 31)
            record.date_due = record.date_to + relativedelta(days=60 if record.entity_type == 'partnership' else 120)

    @api.depends('year')
    def _compute_name(self):
        for record in self:
            record.name = _("Annual WHT Statement %(year)s", year=record.year)

    @api.depends('line_ids.base_amount', 'line_ids.tax_amount', 'line_ids.monthly_tax')
    def _compute_totals(self):
        for record in self:
            record.base_total = sum(record.line_ids.mapped('base_amount'))
            record.tax_total = sum(record.line_ids.mapped('tax_amount'))
            record.monthly_tax_total = sum(record.line_ids.mapped('monthly_tax'))

    def _compute_missing_months(self):
        for record in self:
            if not record.compute_date:
                record.missing_months = False
                continue
            items = record._om_wht_items(record.company_id, record.date_from, record.date_to)
            months = sorted({item['line'].date.replace(day=1) for item in items})
            filed = set(self.env['om.l10n.sa.wht.return'].search([
                ('company_id', '=', record.company_id.id), ('state', '=', 'filed'),
                ('date_from', '>=', record.date_from), ('date_from', '<=', record.date_to)]).mapped('date_from'))
            record.missing_months = ', '.join(month.strftime('%b') for month in months if month not in filed) or False

    def action_compute(self):
        Line = self.env['om.l10n.sa.wht.annual.line'].with_context(om_sa_wht_compute=True)
        for record in self:
            if record.state != 'draft':
                raise UserError(_("Reset the statement to draft to compute it again."))
            groups = record._om_wht_group(
                record._om_wht_items(record.company_id, record.date_from, record.date_to), record.currency_id)
            monthly = {}
            for line in self.env['om.l10n.sa.wht.return.line'].search([
                    ('return_id.company_id', '=', record.company_id.id), ('return_id.state', '=', 'filed'),
                    ('return_id.date_from', '>=', record.date_from), ('return_id.date_from', '<=', record.date_to)]):
                key = (line.partner_id.id, line.category)
                monthly[key] = monthly.get(key, 0.0) + line.tax_amount
            existing = {(line.partner_id.id, line.category): line for line in record.line_ids}
            for key in set(groups) | set(monthly):
                group = groups.get(key) or {'base': 0.0, 'tax': 0.0}
                vals = {'computed_base': group['base'], 'computed_tax': group['tax'],
                        'monthly_tax': record.currency_id.round(monthly.get(key, 0.0))}
                line = existing.pop(key, None)
                if line:
                    if not line.is_manual:
                        vals.update(base_amount=group['base'], tax_amount=group['tax'])
                    line.with_context(om_sa_wht_compute=True).write(vals)
                else:
                    Line.create({'annual_id': record.id, 'partner_id': key[0], 'category': key[1],
                                 'base_amount': group['base'], 'tax_amount': group['tax'], **vals})
            for line in existing.values():
                if line.is_manual:
                    line.with_context(om_sa_wht_compute=True).write(
                        {'computed_base': 0.0, 'computed_tax': 0.0, 'monthly_tax': 0.0})
                else:
                    line.with_context(om_sa_wht_compute=True).unlink()
            record.with_context(om_sa_wht_compute=True).compute_date = fields.Datetime.now()
        return True

    def action_file(self):
        for record in self:
            if not record.compute_date:
                raise UserError(_("Compute the statement before marking it as filed."))
            if not record.zatca_reference or not record.filing_date:
                raise UserError(_("Give the ZATCA reference and the filing date of the statement first."))
        self.write({'state': 'filed'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def write(self, vals):
        if not self.env.context.get('om_sa_wht_compute'):
            free = {'state', 'zatca_reference', 'filing_date', 'message_main_attachment_id'}
            if set(vals) - free and any(record.state == 'filed' for record in self) and vals.get('state') != 'draft':
                raise UserError(_("A filed statement cannot be changed: reset it to draft first."))
        return super().write(vals)

    def unlink(self):
        if any(record.state == 'filed' for record in self):
            raise UserError(_("A filed statement cannot be deleted: reset it to draft first."))
        return super().unlink()


class SaWhtAnnualLine(models.Model):
    _name = 'om.l10n.sa.wht.annual.line'
    _description = 'Saudi Annual WHT Statement Line'
    _order = 'annual_id, category, partner_id, id'
    _check_company_auto = True

    annual_id = fields.Many2one('om.l10n.sa.wht.annual', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='annual_id.company_id', store=True)
    currency_id = fields.Many2one(related='annual_id.currency_id')
    state = fields.Selection(related='annual_id.state')
    partner_id = fields.Many2one('res.partner', string='Payee', required=True)
    country_id = fields.Many2one(related='partner_id.country_id', string='Country')
    category = fields.Selection(CATEGORIES, required=True)
    base_amount = fields.Monetary(string='Amount Paid')
    tax_amount = fields.Monetary(string='Tax Withheld')
    computed_base = fields.Monetary(string='Amount Paid (Books)', readonly=True)
    computed_tax = fields.Monetary(string='Tax Withheld (Books)', readonly=True)
    monthly_tax = fields.Monetary(string='Filed Monthly', readonly=True,
                                  help="Tax of this payee and category in the filed monthly returns of the year.")
    difference = fields.Monetary(compute='_compute_difference', help="Tax withheld minus the filed monthly returns.")
    is_manual = fields.Boolean(string='Edited', readonly=True)
    note = fields.Char()

    @api.depends('tax_amount', 'monthly_tax')
    def _compute_difference(self):
        for line in self:
            line.difference = line.tax_amount - line.monthly_tax

    def _om_check_editable(self):
        if not self.env.context.get('om_sa_wht_compute') and any(line.state == 'filed' for line in self):
            raise UserError(_("A filed statement cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('om_sa_wht_compute'):
            vals_list = [{**vals, 'is_manual': True} for vals in vals_list]
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_sa_wht_compute') and {'base_amount', 'tax_amount'}.intersection(vals):
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()
