from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmL10nInTdsCertificate(models.Model):
    _name = 'om.l10n.in.tds.certificate'
    _description = 'Lower / Nil Deduction Certificate'
    _inherit = ['mail.thread']
    _order = 'date_to desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Certificate Number', required=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    pan_entity_id = fields.Many2one(
        'l10n_in.pan.entity', string='Deductee PAN', required=True, index=True, tracking=True)
    partner_ids = fields.One2many(related='pan_entity_id.partner_ids', string='Deductees')
    section_id = fields.Many2one(
        'om.l10n.in.tds.section', string='Section', required=True, tracking=True,
        domain="[('kind', '=', 'tds')]")
    certificate_type = fields.Selection([
        ('lower', 'Lower deduction'),
        ('nil', 'No deduction'),
    ], string='Type', required=True, default='lower', tracking=True)
    rate = fields.Float(string='Rate (%)', digits=(16, 4), tracking=True)
    date_from = fields.Date(string='Valid From', required=True, tracking=True)
    date_to = fields.Date(string='Valid To', required=True, tracking=True)
    amount_limit = fields.Monetary(
        string='Amount Limit', currency_field='currency_id', tracking=True,
        help="Amount paid or credited up to which the certificate rate applies; empty for no limit. Above it, "
             "the normal rate applies.")
    consumed_amount = fields.Monetary(string='Used', currency_field='currency_id', compute='_compute_consumed')
    remaining_amount = fields.Monetary(string='Remaining', currency_field='currency_id', compute='_compute_consumed')
    line_ids = fields.One2many('account.move.line', 'om_tds_certificate_id', string='Bill Lines', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    attachment = fields.Binary(string='Certificate File', attachment=True, copy=False)
    attachment_name = fields.Char()
    active = fields.Boolean(default=True)
    note = fields.Text()

    _number_company_uniq = models.Constraint(
        'unique (name, pan_entity_id, section_id, company_id)',
        'This certificate is already registered for this PAN and section.',
    )

    @api.depends('pan_entity_id', 'section_id', 'name')
    def _compute_display_name(self):
        for certificate in self:
            certificate.display_name = '%s (%s)' % (certificate.name, certificate.section_id.code or '')

    @api.constrains('date_from', 'date_to', 'rate', 'certificate_type')
    def _check_values(self):
        for certificate in self:
            if certificate.date_to < certificate.date_from:
                raise ValidationError(self.env._("A certificate cannot end before it starts."))
            if certificate.rate < 0:
                raise ValidationError(self.env._("The rate of a certificate cannot be negative."))
            if certificate.certificate_type == 'nil' and certificate.rate:
                raise ValidationError(self.env._("A no deduction certificate has a rate of 0."))

    @api.onchange('certificate_type')
    def _onchange_certificate_type(self):
        if self.certificate_type == 'nil':
            self.rate = 0.0

    @api.depends('amount_limit', 'line_ids.om_tds_certificate_base', 'line_ids.parent_state')
    def _compute_consumed(self):
        for certificate in self:
            certificate.consumed_amount = certificate._om_consumed()
            certificate.remaining_amount = max(certificate.amount_limit - certificate.consumed_amount, 0.0) \
                if certificate.amount_limit else 0.0

    def _om_consumed(self, exclude_move=None):
        """ Amount paid or credited under this certificate on posted bills. """
        self.ensure_one()
        if not self.id:
            return 0.0
        domain = [('om_tds_certificate_id', '=', self.id), ('parent_state', '=', 'posted')]
        if exclude_move:
            domain.append(('move_id', 'not in', exclude_move.ids))
        return sum(self.env['account.move.line'].sudo().search(domain).mapped('om_tds_certificate_base'))

    @api.model
    def _om_find(self, company, pan, sections, day):
        return self.search([
            ('company_id', 'child_of', company.root_id.id),
            ('pan_entity_id', '=', pan.id),
            ('section_id', 'in', sections.ids),
            ('date_from', '<=', day),
            ('date_to', '>=', day),
        ], order='date_from desc, id desc', limit=1)
