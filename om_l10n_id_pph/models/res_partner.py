from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_id_pph_facility_ids = fields.One2many('om.l10n.id.pph.facility', 'partner_id', string='PPh Facilities')
    om_id_pph_facility_count = fields.Integer(compute='_compute_om_id_pph_facility_count')

    @api.depends('om_id_pph_facility_ids')
    def _compute_om_id_pph_facility_count(self):
        for partner in self:
            partner.om_id_pph_facility_count = len(partner.om_id_pph_facility_ids)

    def _om_id_is_resident(self):
        """ Resident income recipient (BPPU) unless the commercial partner is in another country (BPNR). """
        self.ensure_one()
        country = self.commercial_partner_id.country_id
        return not country or country.code == 'ID'

    def _om_id_tin(self):
        """ NPWP of the recipient, or the NIK for an individual without NPWP (16 digits). """
        self.ensure_one()
        partner = self.commercial_partner_id
        vat = ''.join(ch for ch in (partner.vat or '') if ch.isalnum())
        if not vat and partner.l10n_id_buyer_document_type == 'NIK':
            vat = ''.join(ch for ch in (partner.l10n_id_buyer_document_number or '') if ch.isalnum())
        return vat

    def _om_id_tku(self):
        """ ID TKU (22 digits) = NPWP / NIK + the 6-digit branch number of the partner (000000 = head office). """
        self.ensure_one()
        tin = self._om_id_tin()
        return tin + self._l10n_id_efaktur_tku_branch() if tin else ''

    def action_om_id_pph_facilities(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_id_pph.action_om_l10n_id_pph_facility')
        action['domain'] = [('partner_id', '=', self.commercial_partner_id.id)]
        action['context'] = {'default_partner_id': self.commercial_partner_id.id}
        return action
