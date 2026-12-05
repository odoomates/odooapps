from odoo import api, fields, models

# UAE registration numbers of the partner, in the order of preference. The value gives the registration type written
# in the PINT AE e-invoice (BTAE-15/16): TL trade licence, CD Cabinet Decision, EID Emirates ID, PAS passport.
AE_REGISTRATION_TYPES = {
    'om_ae_trade_licence': 'TL',
    'om_ae_cabinet_decision': 'CD',
    'om_ae_emirates_id': 'EID',
    'om_ae_passport_number': 'PAS',
}


class ResPartner(models.Model):
    _inherit = 'res.partner'

    ubl_cii_format = fields.Selection(
        selection_add=[('pint_ae', "UAE (Peppol PINT AE)")],
        ondelete={'pint_ae': 'set null'},
    )
    om_ae_trade_licence = fields.Char(
        string="Trade Licence",
        help="UAE commercial or trade licence number.",
    )
    om_ae_cabinet_decision = fields.Char(
        string="Cabinet Decision",
        help="Number of the UAE Cabinet Decision establishing the entity.",
    )
    om_ae_emirates_id = fields.Char(
        string="Emirates ID",
        help="UAE identity card number, e.g. 784-1990-1234567-1.",
    )
    om_ae_passport_number = fields.Char(
        string="Passport Number",
        help="Passport number, for a person without a UAE licence or Emirates ID.",
    )
    om_ae_issuing_authority = fields.Char(
        string="Licence Issuing Authority",
        help="Authority that issued the trade licence, e.g. the economic department of the emirate or a free zone "
             "authority. Written in the UAE e-invoice next to the trade licence number.",
    )
    om_ae_passport_country_id = fields.Many2one(
        comodel_name='res.country',
        string="Passport Issuing Country",
    )

    def _om_ae_registration(self):
        """(type, number) of the UAE registration of the commercial partner: trade licence, Cabinet Decision,
        Emirates ID or passport, in this order of preference. (None, None) when none is set."""
        self.ensure_one()
        commercial_partner = self.commercial_partner_id
        for field_name, registration_type in AE_REGISTRATION_TYPES.items():
            if commercial_partner[field_name]:
                return registration_type, commercial_partner[field_name]
        return None, None

    def _om_ae_suggested_format(self):
        """PINT AE for the VAT registered UAE customers; others can choose it on the partner."""
        self.ensure_one()
        commercial_partner = self.commercial_partner_id
        if commercial_partner._deduce_country_code() == 'AE' and commercial_partner.vat:
            return 'pint_ae'
        return False

    def _get_edi_builder(self):
        # EXTENDS 'account_edi_ubl_cii'
        if self.ubl_cii_format == 'pint_ae':
            return self.env['account.edi.xml.pint_ae']
        return super()._get_edi_builder()

    @api.depends('peppol_eas', 'vat', 'country_id')
    def _compute_ubl_cii_format(self):
        # EXTENDS 'account_edi_ubl_cii'
        super()._compute_ubl_cii_format()
        for partner in self:
            if not partner.ubl_cii_format:
                partner.ubl_cii_format = partner._om_ae_suggested_format()
