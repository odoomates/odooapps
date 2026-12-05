from datetime import date, timedelta

from odoo import api, fields, models

from .tds_return import QUARTERS


class OmL10nInTdsForm16(models.Model):
    _name = 'om.l10n.in.tds.form16'
    _description = 'TDS / TCS Certificate (Form 16A / 27D)'
    _inherit = ['mail.thread']
    _order = 'date_from desc, partner_id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    direction = fields.Selection([
        ('issued', 'Issued to a deductee / collectee'),
        ('received', 'Received from a deductor / collector'),
    ], required=True, default='received', tracking=True)
    form_type = fields.Selection([
        ('16a', 'Form 16A (TDS)'),
        ('27d', 'Form 27D (TCS)'),
    ], string='Form', required=True, default='16a', tracking=True)
    partner_id = fields.Many2one('res.partner', string='Partner', required=True, index=True, tracking=True)
    pan = fields.Char(related='partner_id.l10n_in_pan_entity_id.name', string='PAN')
    tan = fields.Char(related='partner_id.l10n_in_tan', string='TAN')
    year_start = fields.Integer(string='Financial Year', required=True,
                                default=lambda self: self.env['om.l10n.in.tds.return']._default_year_start())
    quarter = fields.Selection([(q, q) for q in QUARTERS], required=True, default='Q1')
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    books_amount = fields.Monetary(string='Amount in the Books', compute='_compute_books_amount')
    certificate_number = fields.Char(tracking=True)
    certificate_date = fields.Date(tracking=True)
    certificate_amount = fields.Monetary(string='Amount on the Certificate', tracking=True)
    difference = fields.Monetary(compute='_compute_books_amount')
    attachment = fields.Binary(string='Certificate File', attachment=True, copy=False)
    attachment_name = fields.Char()
    state = fields.Selection([
        ('pending', 'Pending'),
        ('done', 'Received / Issued'),
    ], default='pending', tracking=True)

    _period_uniq = models.Constraint(
        'unique (company_id, direction, form_type, partner_id, year_start, quarter)',
        'A certificate for this partner and quarter is already tracked.',
    )

    @api.depends('partner_id', 'form_type', 'quarter', 'year_start')
    def _compute_display_name(self):
        for record in self:
            record.display_name = '%s %s %s-%02d %s' % (
                'Form 16A' if record.form_type == '16a' else 'Form 27D', record.quarter, record.year_start,
                (record.year_start + 1) % 100, record.partner_id.name or '')

    @api.depends('year_start', 'quarter')
    def _compute_dates(self):
        for record in self:
            first, last = QUARTERS[record.quarter or 'Q1']
            year = record.year_start + (1 if record.quarter == 'Q4' else 0)
            record.date_from = date(year, first, 1)
            record.date_to = (date(year, last + 1, 1) if last < 12 else date(year + 1, 1, 1)) - timedelta(days=1)

    def _books_domain(self):
        self.ensure_one()
        kind = 'tds' if self.form_type == '16a' else 'tcs'
        # TDS we deduct and TCS a vendor collects sit on purchase taxes; TDS a customer deducts and TCS we
        # collect on sale taxes.
        own_side = (self.direction == 'issued') == (kind == 'tds')
        return [
            ('company_id', 'child_of', self.company_id.root_id.id),
            ('parent_state', '=', 'posted'),
            ('tax_line_id.om_tds_section_id.kind', '=', kind),
            ('tax_line_id.type_tax_use', '=', 'purchase' if own_side else 'sale'),
            ('partner_id.commercial_partner_id', '=', self.partner_id.commercial_partner_id.id),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
        ]

    @api.depends('partner_id', 'date_from', 'date_to', 'direction', 'form_type', 'certificate_amount')
    def _compute_books_amount(self):
        for record in self:
            if not record.partner_id or not record.date_from:
                record.books_amount = record.difference = 0.0
                continue
            lines = self.env['account.move.line'].search(record._books_domain())
            record.books_amount = abs(sum(lines.mapped('balance')))
            record.difference = record.certificate_amount - record.books_amount if record.certificate_amount else 0.0

    def action_done(self):
        self.state = 'done'

    def action_pending(self):
        self.state = 'pending'

    @api.model
    def _generate(self, company, year_start, quarter, direction, form_type):
        """ Create the missing certificates of a quarter: one per partner with tax in the books. """
        probe = self.new({'company_id': company.id, 'year_start': year_start, 'quarter': quarter,
                          'direction': direction, 'form_type': form_type})
        domain = [term for term in probe._books_domain() if term[0] != 'partner_id.commercial_partner_id']
        lines = self.env['account.move.line'].search(domain)
        existing = self.search([('company_id', '=', company.id), ('year_start', '=', year_start),
                                ('quarter', '=', quarter), ('direction', '=', direction),
                                ('form_type', '=', form_type)]).partner_id
        partners = lines.partner_id.commercial_partner_id - existing
        return self.create([{
            'company_id': company.id, 'partner_id': partner.id, 'year_start': year_start, 'quarter': quarter,
            'direction': direction, 'form_type': form_type,
        } for partner in partners])
