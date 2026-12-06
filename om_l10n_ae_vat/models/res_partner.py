from odoo import api, fields, models

from odoo.addons.om_l10n_gcc.models import gcc


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_ae_trn_warning = fields.Char(compute='_compute_om_ae_trn_warning')

    @api.depends('vat', 'country_id')
    def _compute_om_ae_trn_warning(self):
        for partner in self:
            partner.om_ae_trn_warning = self.env._(
                "A UAE Tax Registration Number (TRN) has 15 digits: please check %(vat)s.", vat=partner.vat,
            ) if partner.country_id.code == 'AE' and partner.vat and \
                gcc.tax_number_problem('ae', partner.vat) == 'format' else False
