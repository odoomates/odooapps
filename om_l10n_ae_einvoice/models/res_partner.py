from odoo import api, fields, models
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# UAE registration numbers kept in the partner's identifiers. The key gives the registration type written in the
# PINT AE e-invoice (BTAE-15/16): TL trade licence, CD Cabinet Decision, EID Emirates ID, PAS passport.
AE_IDENTIFIERS_METADATA = {
    'AE_TL': {
        'sequence': 10,
        'label': _lt('Trade Licence'),
        'help': _lt('UAE commercial or trade licence number.'),
        'category': 'EN',
        'countries': ['AE'],
    },
    'AE_CD': {
        'sequence': 20,
        'label': _lt('Cabinet Decision'),
        'help': _lt('Number of the UAE Cabinet Decision establishing the entity.'),
        'category': 'EN',
        'countries': ['AE'],
    },
    'AE_EID': {
        'sequence': 30,
        'label': _lt('Emirates ID'),
        'help': _lt('UAE identity card number.'),
        'placeholder': '784-1990-1234567-1',
        'category': 'CN',
        'countries': ['AE'],
    },
    'AE_PAS': {
        'sequence': 40,
        'label': _lt('Passport Number'),
        'help': _lt('Passport number, for a person without a UAE licence or Emirates ID.'),
        'category': 'CN',
        'countries': ['AE'],
    },
}
AE_REGISTRATION_TYPES = {'AE_TL': 'TL', 'AE_CD': 'CD', 'AE_EID': 'EID', 'AE_PAS': 'PAS'}


class ResPartner(models.Model):
    _inherit = 'res.partner'

    invoice_edi_format = fields.Selection(selection_add=[('pint_ae', "UAE (Peppol PINT AE)")])
    om_ae_issuing_authority = fields.Char(
        string="Licence Issuing Authority",
        help="Authority that issued the trade licence, e.g. the economic department of the emirate or a free zone "
             "authority. Written in the UAE e-invoice next to the trade licence number.",
    )
    om_ae_passport_country_id = fields.Many2one(
        comodel_name='res.country',
        string="Passport Issuing Country",
    )

    @api.model
    def _get_all_additional_identifiers_metadata(self):
        # EXTENDS 'base'
        return {**super()._get_all_additional_identifiers_metadata(), **AE_IDENTIFIERS_METADATA}

    def _om_ae_registration(self):
        """(type, number) of the UAE registration of the commercial partner: trade licence, Cabinet Decision,
        Emirates ID or passport, in this order of preference. (None, None) when none is set."""
        self.ensure_one()
        identifiers = self.commercial_partner_id.additional_identifiers or {}
        for key, registration_type in AE_REGISTRATION_TYPES.items():
            if identifiers.get(key):
                return registration_type, identifiers[key]
        return None, None

    def _get_edi_builder(self, invoice_edi_format):
        # EXTENDS 'account_edi_ubl_cii'
        if invoice_edi_format == 'pint_ae':
            return self.env['account.edi.xml.pint_ae']
        return super()._get_edi_builder(invoice_edi_format)

    def _get_ubl_cii_formats_info(self):
        # EXTENDS 'account_edi_ubl_cii'
        formats_info = super()._get_ubl_cii_formats_info()
        # Not sent through Odoo's Peppol access point: the file goes to the company's own UAE service provider.
        formats_info['pint_ae'] = {'countries': ['AE'], 'on_peppol': False}
        return formats_info

    def _get_suggested_ubl_cii_edi_format(self):
        # EXTENDS 'account_edi_ubl_cii'
        # Only VAT registered UAE customers get the format by default; others can choose it on the partner.
        suggested = super()._get_suggested_ubl_cii_edi_format()
        if suggested == 'pint_ae' and not self.commercial_partner_id.vat:
            return False
        return suggested
