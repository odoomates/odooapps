from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from . import msme_rules


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_msme_agreed_days = fields.Integer(
        string="MSME Agreed Payment Days",
        help="Payment period agreed in writing with this micro or small supplier, in days from the acceptance of "
             "the goods or services (section 15 of the MSMED Act: at most 45). Leave 0 without a written "
             "agreement: the bill is then due 15 days after acceptance.")
    om_msme_covered = fields.Boolean(
        string="Covered by the MSMED Act", compute='_compute_om_msme_covered',
        help="The PAN entity of the partner is a micro or small enterprise that is not a trader: the payment limit "
             "of section 15, the interest of section 16, section 43B(h) and MSME Form 1 apply. A partner without "
             "a PAN entity is not an MSME.")

    @api.depends('l10n_in_pan_entity_id.msme_type', 'l10n_in_pan_entity_id.om_msme_activity')
    def _compute_om_msme_covered(self):
        for partner in self:
            entity = partner.l10n_in_pan_entity_id
            partner.om_msme_covered = entity.msme_type in ('micro', 'small') \
                and entity.om_msme_activity != 'trading'

    @api.constrains('om_msme_agreed_days')
    def _check_om_msme_agreed_days(self):
        for partner in self:
            if not 0 <= partner.om_msme_agreed_days <= msme_rules.MAX_AGREED_DAYS:
                raise ValidationError(_("The agreed payment days of an MSME supplier must be between 0 and 45."))

    @api.model
    def _commercial_fields(self):
        return super()._commercial_fields() + ['om_msme_agreed_days']

    def _om_msme_pan(self):
        """PAN of the supplier: its PAN entity, else characters 3 to 12 of its GSTIN."""
        self.ensure_one()
        partner = self.commercial_partner_id
        if partner.l10n_in_pan_entity_id:
            return partner.l10n_in_pan_entity_id.name
        vat = (partner.vat or '').upper()
        return vat[2:12] if len(vat) == 15 else ''
