import re

from odoo import api, models, _
from odoo.addons.account_edi_ubl_cii.models.account_edi_common import FloatFmt

from .account_move import PINT_AE_CUSTOMIZATION_ID

# Emirate of the address (core res.country.state codes) -> PINT AE country subdivision code (IBR-128-AE).
AE_EMIRATE_CODES = {
    'AZ': 'AUH',
    'DU': 'DXB',
    'SH': 'SHJ',
    'UQ': 'UAQ',
    'FU': 'FUJ',
    'AJ': 'AJM',
    'RK': 'RAK',
}
AE_TAX_CATEGORIES = {'S', 'Z', 'E', 'O', 'AE'}
AE_EXEMPTION_CODES = {'DL8.46.1', 'DL8.46.2', 'DL8.46.3', 'DL8.46.4'}

# Predefined endpoints of the PINT AE specification (scheme 0235).
AE_ENDPOINT_SCHEME = '0235'
AE_ENDPOINT_DEEMED_SUPPLY = '9900000097'
AE_ENDPOINT_NOT_IN_SCOPE = '9900000098'
AE_ENDPOINT_EXPORT = '9900000099'

TRN_RE = re.compile(r'^1\d{12}03$')  # IBR-132-AE: 15 digits, starting with 1, ending with 03
TIN_RE = re.compile(r'^1\d{9}$')  # IBR-148-AE: 10 digits, starting with 1

TEMPLATES = {
    'InvoiceType_template': 'om_l10n_ae_einvoice.ubl_pint_ae_InvoiceType',
    'CreditNoteType_template': 'om_l10n_ae_einvoice.ubl_pint_ae_CreditNoteType',
    'InvoiceLineType_template': 'om_l10n_ae_einvoice.ubl_pint_ae_InvoiceLineType',
    'CreditNoteLineType_template': 'om_l10n_ae_einvoice.ubl_pint_ae_CreditNoteLineType',
    'DeliveryType_template': 'om_l10n_ae_einvoice.ubl_pint_ae_DeliveryType',
}


def _digits(value):
    return re.sub(r'\D', '', value or '')


class AccountEdiXmlPintAe(models.AbstractModel):
    _name = 'account.edi.xml.pint_ae'
    _inherit = ['account.edi.xml.ubl_bis3']
    _description = "UAE implementation of Peppol International (PINT) model for Billing"
    """
    PINT AE is the UAE specialisation of Peppol PINT Billing, used by the UAE e-invoicing programme.

    * PINT AE documentation: https://docs.peppol.eu/poac/ae/pint-ae/bis/
    """

    def _export_invoice_filename(self, invoice):
        # OVERRIDE account_edi_ubl_cii
        return f"{invoice.name.replace('/', '_')}_pint_ae.xml"

    def _can_export_selfbilling(self):
        # Self-billing has its own UAE specification (PINT AE self-billing), not covered here.
        return False

    @api.model
    def _get_customization_ids(self):
        # EXTENDS account.edi.xml.ubl_21
        return {**super()._get_customization_ids(), 'pint_ae': PINT_AE_CUSTOMIZATION_ID}

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _om_ae_trn(self, partner):
        commercial_partner = partner.commercial_partner_id
        if commercial_partner.country_code != 'AE':
            return None
        return _digits(commercial_partner.vat) or None

    def _om_ae_tin(self, partner):
        """Tax identification number used as the Peppol endpoint (scheme 0235): the Peppol endpoint of the partner
        when it is a 10 digit TIN, else the first 10 digits of the TRN, as in the PINT AE examples."""
        commercial_partner = partner.commercial_partner_id
        if commercial_partner.peppol_eas == AE_ENDPOINT_SCHEME and TIN_RE.match(commercial_partner.peppol_endpoint or ''):
            return commercial_partner.peppol_endpoint
        trn = self._om_ae_trn(partner)
        if trn and len(trn) == 15:
            return trn[:10]
        return None

    def _om_ae_line_categories(self, vals):
        """Tax categories of the lines, as written in their ClassifiedTaxCategory."""
        return [
            category
            for line_vals in vals['vals']['line_vals']
            for category in line_vals['item_vals'].get('classified_tax_category_vals') or []
        ]

    def _om_ae_is_out_of_scope_document(self, vals):
        """480 / 81: a supplier without TRN, or a document with only exempt and out of scope lines."""
        if not self._om_ae_trn(vals['supplier']):
            return True
        codes = {category['id'] for category in self._om_ae_line_categories(vals)}
        return bool(codes) and codes <= {'E', 'O'}

    def _om_ae_delivery_partner(self, invoice):
        return invoice.partner_shipping_id or invoice.partner_id

    # -------------------------------------------------------------------------
    # EXPORT: parties
    # -------------------------------------------------------------------------

    def _get_partner_address_vals(self, partner):
        # EXTENDS account.edi.xml.ubl_bis3
        vals = super()._get_partner_address_vals(partner)
        if partner.country_id.code == 'AE':
            vals['country_subentity'] = AE_EMIRATE_CODES.get(partner.state_id.code)
        return vals

    def _get_partner_party_identification_vals_list(self, partner):
        # EXTENDS account.edi.xml.ubl_bis3
        vals_list = super()._get_partner_party_identification_vals_list(partner)
        partner = partner.commercial_partner_id
        if partner.country_code == 'AE' and not self._om_ae_trn(partner):
            # IBR-135-AE: a buyer without TRN is identified by its licence, Emirates ID or passport number.
            _registration_type, number = partner._om_ae_registration()
            if number:
                vals_list = [{'id': number}]
        return vals_list

    def _get_partner_party_tax_scheme_vals_list(self, partner, role):
        # EXTENDS account.edi.xml.ubl_bis3
        vals_list = super()._get_partner_party_tax_scheme_vals_list(partner, role)
        partner = partner.commercial_partner_id
        if partner.country_code != 'AE':
            # Without a tax number there is no tax scheme to give (not the Peppol endpoint as BIS 3 does).
            return vals_list if partner.vat and partner.vat != '/' else []
        if trn := self._om_ae_trn(partner):
            # IBT-031 / IBT-048: the TRN, once, with the VAT scheme.
            return [{'company_id': trn, 'tax_scheme_vals': {'id': 'VAT'}}]
        if role == 'supplier' and (tin := self._om_ae_tin(partner)):
            # IBT-032: a seller without TRN gives its TIN, with another scheme than VAT.
            return [{'company_id': tin, 'tax_scheme_vals': {'id': 'TIN'}}]
        return []

    def _get_partner_party_legal_entity_vals_list(self, partner):
        # EXTENDS account.edi.xml.ubl_bis3
        vals_list = super()._get_partner_party_legal_entity_vals_list(partner)
        partner = partner.commercial_partner_id
        if partner.country_code != 'AE':
            return vals_list
        registration_type, number = partner._om_ae_registration()
        attrs = {}
        if number:
            # BTAE-15/16 registration type, BTAE-12/11 issuing authority, BTAE-18/19 passport country.
            attrs['schemeAgencyID'] = registration_type
            if registration_type == 'PAS':
                agency_name = partner.om_ae_passport_country_id.code
            else:
                agency_name = partner.om_ae_issuing_authority
            if agency_name:
                attrs['schemeAgencyName'] = agency_name
        return [{
            'commercial_partner': partner,
            'registration_name': partner.name,
            'company_id': number,
            'company_id_attrs': attrs,
        }]

    def _om_ae_endpoint(self, partner, invoice, role, default_endpoint):
        """EndpointID of the seller (its TIN) or of the buyer (TIN or one of the predefined endpoints)."""
        if role == 'supplier':
            return self._om_ae_tin(partner)
        if invoice.om_ae_deemed_supply:
            return AE_ENDPOINT_DEEMED_SUPPLY
        if tin := self._om_ae_tin(partner):
            return tin
        if invoice.om_ae_export:
            return None if default_endpoint else AE_ENDPOINT_EXPORT  # the buyer's own Peppol address
        if partner.commercial_partner_id.country_code == 'AE':
            return AE_ENDPOINT_NOT_IN_SCOPE
        return None

    # -------------------------------------------------------------------------
    # EXPORT: taxes and lines
    # -------------------------------------------------------------------------

    def _get_tax_category_list(self, invoice, taxes):
        # EXTENDS account.edi.xml.ubl_bis3
        vals_list = super()._get_tax_category_list(invoice, taxes)
        for vals in vals_list:
            if vals['id'] in ('E', 'O'):
                # ALIGNED-IBRP-E-05 / IBR-121-AE / ALIGNED-IBRP-O-05: no rate for exempt and out of scope.
                vals['percent'] = None
            # Kept for the line, where the generic BIS 3 export drops the exemption reason code.
            vals['om_ae_exemption_reason_code'] = vals.get('tax_exemption_reason_code')
        return vals_list

    def _get_invoice_line_item_vals(self, line, taxes_vals):
        # EXTENDS account.edi.xml.ubl_bis3
        vals = super()._get_invoice_line_item_vals(line, taxes_vals)
        for category in vals['classified_tax_category_vals']:
            if category['id'] == 'E':
                # IBR-167-AE: the exemption reason code is also given on the line.
                category['tax_exemption_reason_code'] = category.get('om_ae_exemption_reason_code')
        if not vals.get('description') and vals.get('name'):
            # IBR-125-AE: the item description is required.
            vals['description'] = vals['name']
        return vals

    def _get_invoice_line_vals(self, line, line_id, taxes_vals):
        # EXTENDS account.edi.xml.ubl_bis3
        vals = super()._get_invoice_line_vals(line, line_id, taxes_vals)
        # IBR-126-AE: base quantity and gross price are required. The line discount is a line allowance,
        # so the gross price equals the net price here.
        vals['price_vals']['base_quantity'] = 1
        vals['price_vals']['om_ae_gross_price'] = True
        vals['item_price_extension_vals'] = self._om_ae_line_aed_amounts(line, taxes_vals, vals)
        return vals

    def _om_ae_line_aed_amounts(self, line, taxes_vals, line_vals):
        """BTAE-10 line amount with VAT and BTAE-08 line VAT, both in AED (ItemPriceExtension)."""
        company_currency = line.company_id.currency_id
        vat_amount = sum(
            tax_values['tax_amount']
            for tax_details in taxes_vals.get('tax_details', {}).values()
            for tax_values in tax_details['group_tax_details']
            if tax_values['tax_repartition_line'].tax_id.amount >= 0.0
        )
        line_amount = taxes_vals.get('base_amount', 0.0) + vat_amount
        categories = {category['id'] for category in line_vals['item_vals'].get('classified_tax_category_vals') or []}
        return {
            'currency': company_currency,
            'currency_dp': company_currency.decimal_places,
            'amount': company_currency.round(line_amount),
            # IBR-104-AE / IBR-163-AE: the line VAT is given, except on exempt lines.
            'tax_amount': None if categories == {'E'} else company_currency.round(vat_amount),
        }

    # -------------------------------------------------------------------------
    # EXPORT: document
    # -------------------------------------------------------------------------

    def _get_delivery_vals_list(self, invoice):
        # EXTENDS account.edi.xml.ubl_bis3
        vals_list = super()._get_delivery_vals_list(invoice)
        if invoice.invoice_incoterm_id and invoice.om_ae_export:
            # BTAE-22 incoterms
            for vals in vals_list:
                vals['delivery_terms_id'] = invoice.invoice_incoterm_id.code
                vals['delivery_terms_scheme'] = 'Incoterms'
        return vals_list

    def _get_additional_document_reference_list(self, invoice):
        # EXTENDS account.edi.xml.ubl_20
        vals_list = super()._get_additional_document_reference_list(invoice)
        company_currency = invoice.company_id.currency_id
        if invoice.currency_id != company_currency:
            # BTAE-20 total with VAT in AED.
            vals_list.append({
                'id': company_currency.name,
                'document_type_code': 'aedtotal-incl-vat',
                'document_description': FloatFmt(abs(invoice.amount_total_signed), min_dp=company_currency.decimal_places),
            })
        return vals_list

    def _get_invoice_period_vals_list(self, invoice):
        # EXTENDS account.edi.xml.ubl_20
        vals_list = super()._get_invoice_period_vals_list(invoice)
        if invoice.om_ae_period_start and invoice.om_ae_period_end:
            vals_list = [{'start_date': invoice.om_ae_period_start, 'end_date': invoice.om_ae_period_end}]
        return vals_list

    def _export_invoice_vals(self, invoice):
        # EXTENDS account.edi.xml.ubl_bis3
        vals = super()._export_invoice_vals(invoice)
        vals.update(TEMPLATES)
        document_vals = vals['vals']
        company_currency = invoice.company_id.currency_id
        is_credit_note = vals['document_type'] == 'credit_note'

        document_vals.update({
            'customization_id': self._get_customization_ids()['pint_ae'],
            'profile_id': 'urn:peppol:bis:billing',
            # BTAE-02 invoice transaction type code
            'profile_execution_id': invoice._om_ae_transaction_type_code(),
            # BTAE-07 unique identifier number
            'uuid': invoice._om_ae_get_uuid(),
        })

        # Endpoints
        for role in ('supplier', 'customer'):
            party_vals = document_vals[f'accounting_{role}_party_vals']['party_vals']
            endpoint = self._om_ae_endpoint(vals[role], invoice, role, party_vals.get('endpoint_id'))
            if endpoint:
                party_vals.update({'endpoint_id': endpoint, 'endpoint_id_attrs': {'schemeID': AE_ENDPOINT_SCHEME}})

        # Credit notes: reason (BTAE-03) and preceding invoice.
        if is_credit_note:
            if invoice.om_ae_credit_reason:
                document_vals['discrepancy_response_vals'] = [{'response_code': invoice.om_ae_credit_reason}]
            if invoice.om_ae_credit_reason == 'VD':
                # IBR-055-AE: a volume discount credit note has no preceding invoice reference.
                document_vals.pop('billing_reference_vals', None)
            elif invoice.reversed_entry_id:
                document_vals['billing_reference_vals'] = {
                    'id': invoice.reversed_entry_id.name,
                    'issue_date': invoice.reversed_entry_id.invoice_date,
                }

        if invoice.currency_id != company_currency:
            # BTAE-04 exchange rate
            rate = abs(invoice.amount_total_signed / invoice.amount_total) if invoice.amount_total else 0.0
            document_vals['tax_exchange_rate_vals'] = {
                'source_currency_code': invoice.currency_id.name,
                'target_currency_code': company_currency.name,
                'calculation_rate': FloatFmt(rate, min_dp=1, max_dp=6),
            }

        if invoice.om_ae_free_trade_zone and invoice.om_ae_beneficiary_id:
            # BTAE-01 beneficiary ID
            document_vals['buyer_customer_party_id'] = invoice.om_ae_beneficiary_id
        if invoice.om_ae_disclosed_agent and invoice.om_ae_principal_id:
            # BTAE-14 principal ID
            document_vals['seller_supplier_party_id'] = invoice.om_ae_principal_id

        if self._om_ae_is_out_of_scope_document(vals):
            # 480 invoice out of scope of tax / 81 credit note related to goods or services.
            if vals['document_type'] == 'invoice':
                document_vals['document_type_code'] = 480
            elif is_credit_note:
                document_vals['document_type_code'] = 81
        return vals

    # -------------------------------------------------------------------------
    # EXPORT: checks
    # -------------------------------------------------------------------------

    def _export_invoice_constraints(self, invoice, vals):
        # EXTENDS account.edi.xml.ubl_bis3
        constraints = super()._export_invoice_constraints(invoice, vals)
        # A UAE TRN is written without country prefix (IBR-132-AE).
        constraints.pop('cen_en16931_supplier_vat_country_code', None)
        constraints.pop('cen_en16931_customer_vat_country_code', None)
        constraints.update(self._om_ae_constraints(invoice, vals))
        return constraints

    def _om_ae_registration_constraints(self, partner, registration_type, role):
        if registration_type == 'TL' and not partner.om_ae_issuing_authority:
            return {f'ae_{role}_authority': _("Set the Licence Issuing Authority of %s.", partner.display_name)}
        if registration_type == 'PAS' and not partner.om_ae_passport_country_id:
            return {f'ae_{role}_passport': _("Set the Passport Issuing Country of %s.", partner.display_name)}
        return {}

    def _om_ae_constraints(self, invoice, vals):
        constraints = {}
        document_vals = vals['vals']
        supplier = vals['supplier'].commercial_partner_id
        customer = vals['customer'].commercial_partner_id
        delivery = self._om_ae_delivery_partner(invoice)
        is_credit_note = vals['document_type'] == 'credit_note'

        if invoice.move_type not in ('out_invoice', 'out_refund'):
            constraints['ae_document_type'] = _("Only customer invoices and credit notes are exported in PINT AE.")
            return constraints

        # Negative invoices are not allowed in the UAE: a credit note is issued instead.
        if invoice.currency_id.compare_amounts(invoice.amount_total, 0.0) < 0:
            constraints['ae_negative'] = _("The total of %s is negative: issue a credit note instead.", invoice.display_name)

        # Seller
        supplier_trn = self._om_ae_trn(supplier)
        if supplier.country_code != 'AE':
            constraints['ae_supplier_country'] = _("The company must be in the United Arab Emirates.")
        if supplier_trn and not TRN_RE.match(supplier_trn):
            constraints['ae_supplier_trn'] = _(
                "The TRN of %s must have 15 digits, start with 1 and end with 03.", supplier.display_name)
        if not self._om_ae_tin(supplier):
            constraints['ae_supplier_tin'] = _(
                "Set the TRN of %s, or its 10 digit TIN as Peppol endpoint with the EAS 0235.", supplier.display_name)
        supplier_type, supplier_number = supplier._om_ae_registration()
        if not supplier_number:
            constraints['ae_supplier_registration'] = _(
                "Set the trade licence (or other UAE registration) of %s on the partner.", supplier.display_name)
        constraints.update(self._om_ae_registration_constraints(supplier, supplier_type, 'supplier'))

        # Addresses: street, city and emirate / state (IBR-143-AE, IBR-144-AE, IBR-128-AE).
        for partner in (supplier, customer):
            if not partner.street or not partner.city:
                constraints[f'ae_address_{partner.id}'] = _("Set the street and the city of %s.", partner.display_name)
            if partner.country_code == 'AE' and partner.state_id.code not in AE_EMIRATE_CODES:
                constraints[f'ae_emirate_{partner.id}'] = _("Set the emirate (state) of %s.", partner.display_name)
            elif partner.country_code != 'AE' and not partner.state_id:
                constraints[f'ae_state_{partner.id}'] = _("Set the state or region of %s.", partner.display_name)

        # Buyer
        customer_trn = self._om_ae_trn(customer)
        if customer_trn and not TRN_RE.match(customer_trn):
            constraints['ae_customer_trn'] = _(
                "The TRN of %s must have 15 digits, start with 1 and end with 03.", customer.display_name)
        customer_type, customer_number = customer._om_ae_registration()
        if customer.country_code == 'AE' and not customer_trn and not invoice.om_ae_deemed_supply and not customer_number:
            constraints['ae_customer_identifier'] = _(
                "%s has no TRN: set its trade licence, Emirates ID or passport number on the partner.",
                customer.display_name)
        if customer.country_code == 'AE':
            constraints.update(self._om_ae_registration_constraints(customer, customer_type, 'customer'))

        # Transaction types
        if invoice.om_ae_profit_margin:
            constraints['ae_profit_margin'] = _("Profit margin scheme invoices are not supported yet.")
        if invoice.om_ae_free_trade_zone and not invoice.om_ae_beneficiary_id:
            constraints['ae_beneficiary'] = _("A supply involving a free trade zone needs the Beneficiary ID.")
        if invoice.om_ae_disclosed_agent:
            if not invoice.om_ae_principal_id:
                constraints['ae_principal'] = _("Disclosed agent billing needs the Principal TRN.")
            elif _digits(invoice.om_ae_principal_id) == supplier_trn:
                constraints['ae_principal_self'] = _("The Principal TRN must differ from the company's TRN.")
        if invoice.om_ae_summary and not (invoice.om_ae_period_start and invoice.om_ae_period_end):
            constraints['ae_period'] = _("A summary invoice needs the invoicing period.")
        if invoice.om_ae_ecommerce or (invoice.om_ae_export and delivery.country_code != 'AE'):
            if not delivery.street or not delivery.city or not delivery.state_id:
                constraints['ae_delivery'] = _(
                    "Set the street, city and state of the delivery address %s.", delivery.display_name)

        # Credit notes
        if is_credit_note:
            if not invoice.om_ae_credit_reason:
                constraints['ae_credit_reason'] = _("Set the Credit Note Reason of %s.", invoice.display_name)
            elif invoice.om_ae_credit_reason != 'VD' and not (document_vals.get('billing_reference_vals') or {}).get('id'):
                constraints['ae_credit_preceding'] = _(
                    "%s does not refer to the invoice it corrects: create it from that invoice, or use the volume "
                    "discount reason.", invoice.display_name)

        # Tax categories
        out_of_scope = self._om_ae_is_out_of_scope_document(vals)
        for category in self._om_ae_line_categories(vals):
            code = category['id']
            if code not in AE_TAX_CATEGORIES:
                constraints['ae_tax_category'] = _(
                    "Use taxes with a UAE tax category (S, Z, E, O or AE) on every line.")
            elif code == 'AE':
                constraints['ae_reverse_charge'] = _(
                    "Sales under the reverse charge mechanism are not supported yet.")
            elif code == 'E' and category.get('tax_exemption_reason_code') not in AE_EXEMPTION_CODES:
                constraints['ae_exemption_reason'] = _(
                    "Set a UAE exemption reason code (DL8.46.x) on the exempt taxes.")
            elif code == 'S' and out_of_scope:
                constraints['ae_out_of_scope'] = _(
                    "A company without TRN cannot charge VAT in the e-invoice.")
            elif code == 'S' and invoice.currency_id.compare_amounts(category['percent'] or 0.0, 5.0) != 0:
                constraints['ae_standard_rate'] = _("The standard VAT rate must be 5%.")
        return constraints
