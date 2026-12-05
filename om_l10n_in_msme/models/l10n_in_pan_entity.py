from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from . import msme_rules


class L10nInPanEntity(models.Model):
    _inherit = 'l10n_in.pan.entity'

    om_msme_activity = fields.Selection(
        [('manufacturing', 'Manufacturing'), ('services', 'Services'), ('trading', 'Trading')],
        string="MSME Activity", copy=False,
        help="Major activity of the Udyam registration. Retail and wholesale traders may register, but the "
             "Ministry of MSME limits their benefits to priority sector lending (office memorandum of 2 July "
             "2021): the delayed payment rules of the MSMED Act and section 43B(h) are not applied to them.")
    om_msme_registration_date = fields.Date(string="Udyam Registration Date", copy=False)
    om_msme_valid_from = fields.Date(
        string="MSME Valid From", compute='_compute_om_msme_valid_from', store=True, readonly=False, copy=False,
        help="Supplies accepted from this date are covered by the MSMED Act; bills accepted earlier are not. "
             "Defaults to the registration date.")
    om_msme_certificate = fields.Binary(string="Udyam Certificate", copy=False, attachment=True)
    om_msme_certificate_name = fields.Char(string="Udyam Certificate Name", copy=False)

    @api.depends('om_msme_registration_date')
    def _compute_om_msme_valid_from(self):
        for entity in self:
            if not entity.om_msme_valid_from:
                entity.om_msme_valid_from = entity.om_msme_registration_date

    @api.constrains('msme_number')
    def _check_om_msme_number(self):
        if 'import_file' in self.env.context:
            return
        for entity in self:
            if entity.msme_number and not msme_rules.is_valid_udyam(entity.msme_number):
                raise ValidationError(_(
                    "The Udyam registration number %s is not valid. The format is UDYAM-XX-00-0000000: the state "
                    "code, the district code and seven digits.", entity.msme_number))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('msme_number'):
                vals['msme_number'] = msme_rules.normalize_udyam(vals['msme_number'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('msme_number'):
            vals['msme_number'] = msme_rules.normalize_udyam(vals['msme_number'])
        return super().write(vals)
