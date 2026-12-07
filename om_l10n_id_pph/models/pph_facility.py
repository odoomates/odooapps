from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .kop import FACILITIES, FACILITY_ARTICLES, FACILITY_EFFECT


class OmL10nIdPphFacility(models.Model):
    _name = 'om.l10n.id.pph.facility'
    _description = 'Indonesian PPh Facility of an Income Recipient'
    _order = 'partner_id, date_from desc, id desc'

    partner_id = fields.Many2one(
        'res.partner', string='Income Recipient', required=True, index=True, ondelete='cascade',
        domain="[('parent_id', '=', False)]")
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        help="Leave empty when the facility holds for every company.")
    facility = fields.Selection(
        [f for f in FACILITIES if f[0] != 'N/A'], required=True, default='TaxExAr23')
    number = fields.Char(string='Certificate Number', help="Number of the SKB, PP 23 statement, SKD or other letter.")
    date_from = fields.Date(string='Valid From', required=True)
    date_to = fields.Date(string='Valid Until')
    rate = fields.Float(
        digits=(16, 4), compute='_compute_rate', store=True, readonly=False,
        help="Withholding rate under the facility, in percent: the PP 23 / PP 55 final rate or the tax treaty rate "
             "of the SKD. Not used by SKB and DTP (nothing is withheld).")
    kop_ids = fields.Many2many(
        'om.l10n.id.kop', string='Tax Object Codes',
        help="Codes the facility covers. Empty = every code of the articles the facility is for.")
    effect = fields.Selection(
        [('zero', 'Nothing withheld'), ('rate', 'Facility rate')], compute='_compute_effect')
    note = fields.Char()
    active = fields.Boolean(default=True)

    @api.depends('facility')
    def _compute_rate(self):
        for facility in self:
            if facility.facility == 'PP23' and not facility.rate:
                facility.rate = 0.5
            elif FACILITY_EFFECT.get(facility.facility) == 'zero':
                facility.rate = 0.0

    @api.depends('facility')
    def _compute_effect(self):
        for facility in self:
            facility.effect = FACILITY_EFFECT.get(facility.facility, 'rate')

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for facility in self:
            if facility.date_to and facility.date_to < facility.date_from:
                raise ValidationError(self.env._("The end of the validity comes before its start."))

    @api.constrains('rate')
    def _check_rate(self):
        for facility in self:
            if facility.rate < 0 or facility.rate > 100:
                raise ValidationError(self.env._("A facility rate is a percentage between 0 and 100."))

    def _covers(self, kop):
        """ True if the facility applies to the tax object code. """
        self.ensure_one()
        if self.kop_ids:
            return kop in self.kop_ids
        return kop.article in FACILITY_ARTICLES.get(self.facility, ())

    @api.model
    def _om_find(self, partner, company, kop, date):
        """ The facility of the recipient that covers the code on the date, newest first. """
        if not partner or not kop or not date:
            return self.browse()
        facilities = self.search([
            ('partner_id', '=', partner.commercial_partner_id.id),
            ('company_id', 'in', (False, company.id, company.root_id.id)),
            ('date_from', '<=', date),
            '|', ('date_to', '=', False), ('date_to', '>=', date),
        ])
        return facilities.filtered(lambda f: f._covers(kop))[:1]
