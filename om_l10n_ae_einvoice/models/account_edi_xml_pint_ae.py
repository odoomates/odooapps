import re

from odoo import models
from odoo.addons.account_edi_ubl_cii.models.account_edi_common import FloatFmt
from odoo.addons.account_edi_ubl_cii.tools import Invoice, CreditNote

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


def _digits(value):
    return re.sub(r'\D', '', value or '')


def _insert_after(template, after_key, key, value):
    """Copy of a UBL template dict with `key` placed right after `after_key` (keys give the order of the nodes)."""
    result = {}
    for template_key, template_value in template.items():
        result[template_key] = template_value
        if template_key == after_key:
            result[key] = value
    return result


class AccountEdiXmlPint_Ae(models.AbstractModel):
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

    def _get_customization_id(self, process_type='billing'):
        if process_type == 'billing':
            return PINT_AE_CUSTOMIZATION_ID

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _om_ae_trn(self, partner):
        commercial_partner = partner.commercial_partner_id
        if commercial_partner.country_code != 'AE':
            return None
        return _digits(commercial_partner.vat) or None

    def _om_ae_tin(self, partner):
        """Tax identification number used as the Peppol endpoint (scheme 0235): the routing endpoint of the
        partner when it is a 10 digit TIN, else the first 10 digits of the TRN, as in the PINT AE examples."""
        commercial_partner = partner.commercial_partner_id
        if commercial_partner.routing_scheme == AE_ENDPOINT_SCHEME and TIN_RE.match(commercial_partner.routing_endpoint or ''):
            return commercial_partner.routing_endpoint
        trn = self._om_ae_trn(partner)
        if trn and len(trn) == 15:
            return trn[:10]
        return None

    def _om_ae_is_out_of_scope_document(self, vals):
        """480 / 81: a supplier without TRN, or a document with only exempt and out of scope lines."""
        if not self._om_ae_trn(vals['supplier']):
            return True
        codes = {
            line_node_category['cbc:ID']['_text']
            for line_key in ('cac:InvoiceLine', 'cac:CreditNoteLine')
            for line_node in vals['document_node'].get(line_key) or []
            for line_node_category in line_node['cac:Item']['cac:ClassifiedTaxCategory']
        }
        return bool(codes) and codes <= {'E', 'O'}

    # -------------------------------------------------------------------------
    # EXPORT: templates
    # -------------------------------------------------------------------------

    def _om_ae_template(self, template):
        """UBL template with the nodes PINT AE uses beyond the generic ones: BuyerCustomerParty, the delivery
        terms and the line amounts in AED (ItemPriceExtension with its TaxTotal)."""
        delivery = _insert_after(template['cac:Delivery'], 'cac:DeliveryParty', 'cac:DeliveryTerms', {
            'cbc:ID': {},
        })
        template = {**template, 'cac:Delivery': delivery}
        for line_key in ('cac:InvoiceLine', 'cac:CreditNoteLine'):
            if line_template := template.get(line_key):
                extension = {**line_template['cac:ItemPriceExtension'], 'cac:TaxTotal': line_template['cac:TaxTotal']}
                template[line_key] = {**line_template, 'cac:ItemPriceExtension': extension}
        return _insert_after(template, 'cac:SellerSupplierParty', 'cac:BuyerCustomerParty', template['cac:SellerSupplierParty'])

    def _get_document_template(self, vals):
        # EXTENDS account.edi.xml.ubl_20
        return self._om_ae_template(super()._get_document_template(vals))

    def _fill_template_values(self, vals):
        # EXTENDS account.edi.ubl
        super()._fill_template_values(vals)
        template = vals['document_node']['_template']
        if template in (Invoice, CreditNote):
            vals['document_node']['_template'] = self._om_ae_template(template)

    # -------------------------------------------------------------------------
    # EXPORT: header
    # -------------------------------------------------------------------------

    def _ubl_add_customization_id_node(self, vals):
        # EXTENDS account.edi.xml.ubl_bis3
        super()._ubl_add_customization_id_node(vals)
        vals['document_node']['cbc:CustomizationID']['_text'] = PINT_AE_CUSTOMIZATION_ID

    def _ubl_add_profile_id_node(self, vals):
        # EXTENDS account.edi.xml.ubl_bis3
        super()._ubl_add_profile_id_node(vals)
        vals['document_node']['cbc:ProfileID']['_text'] = 'urn:peppol:bis:billing'
        if invoice := vals.get('invoice'):
            # BTAE-02 invoice transaction type code
            vals['document_node']['cbc:ProfileExecutionID'] = {'_text': invoice._om_ae_transaction_type_code()}

    def _ubl_add_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_id_node(vals)
        if invoice := vals.get('invoice'):
            # BTAE-07 unique identifier number
            vals['document_node']['cbc:UUID'] = {'_text': invoice._om_ae_get_uuid()}

    def _ubl_add_invoice_period_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_invoice_period_nodes(vals)
        invoice = vals.get('invoice')
        if invoice and invoice.om_ae_period_start and invoice.om_ae_period_end:
            vals['document_node']['cac:InvoicePeriod'] = {
                'cbc:StartDate': {'_text': invoice.om_ae_period_start},
                'cbc:EndDate': {'_text': invoice.om_ae_period_end},
            }

    def _ubl_add_billing_reference_nodes(self, vals):
        # EXTENDS account.edi.ubl_pint
        super()._ubl_add_billing_reference_nodes(vals)
        invoice = vals.get('invoice')
        if not invoice or not self._is_document(vals, 'credit_note'):
            return
        nodes = vals['document_node']['cac:BillingReference']
        if invoice.om_ae_credit_reason == 'VD':
            # IBR-055-AE: a volume discount credit note has no preceding invoice reference.
            nodes.clear()
            return
        if not nodes and invoice.reversed_entry_id:
            nodes.append({
                'cac:InvoiceDocumentReference': {
                    'cbc:ID': {'_text': invoice.reversed_entry_id.name},
                    'cbc:IssueDate': {'_text': invoice.reversed_entry_id.invoice_date},
                },
            })
        else:
            preceding = {move.name: move for move in invoice.reversed_entry_id}
            for node in nodes:
                reference = node['cac:InvoiceDocumentReference']
                if (move := preceding.get(reference['cbc:ID']['_text'])) and not reference.get('cbc:IssueDate'):
                    reference['cbc:IssueDate'] = {'_text': move.invoice_date}

    def _add_invoice_header_nodes(self, document_node, vals):
        # EXTENDS account.edi.xml.ubl_bis3
        super()._add_invoice_header_nodes(document_node, vals)
        invoice = vals['invoice']
        company_currency = invoice.company_id.currency_id

        if vals['document_type'] == 'credit_note' and invoice.om_ae_credit_reason:
            # BTAE-03 credit note reason code
            document_node['cac:DiscrepancyResponse'] = {
                'cbc:ResponseCode': {'_text': invoice.om_ae_credit_reason},
            }

        if invoice.currency_id != company_currency:
            # BTAE-04 exchange rate and BTAE-20 total with VAT in AED.
            rate = abs(invoice.amount_total_signed / invoice.amount_total) if invoice.amount_total else 0.0
            document_node['cac:TaxExchangeRate'] = {
                'cbc:SourceCurrencyCode': {'_text': invoice.currency_id.name},
                'cbc:TargetCurrencyCode': {'_text': company_currency.name},
                'cbc:CalculationRate': {'_text': FloatFmt(rate, min_dp=1, max_dp=6)},
            }
            document_node['cac:AdditionalDocumentReference'] = [{
                'cbc:ID': {'_text': company_currency.name},
                'cbc:DocumentTypeCode': {'_text': 'aedtotal-incl-vat'},
                'cbc:DocumentDescription': {'_text': FloatFmt(abs(invoice.amount_total_signed), min_dp=company_currency.decimal_places)},
            }]

        if invoice.om_ae_free_trade_zone and invoice.om_ae_beneficiary_id:
            # BTAE-01 beneficiary ID
            document_node['cac:BuyerCustomerParty'] = {'cac:Party': {
                'cac:PartyIdentification': [{'cbc:ID': {'_text': invoice.om_ae_beneficiary_id}}],
            }}
        if invoice.om_ae_disclosed_agent and invoice.om_ae_principal_id:
            # BTAE-14 principal ID
            document_node['cac:SellerSupplierParty'] = {'cac:Party': {
                'cac:PartyIdentification': [{'cbc:ID': {'_text': invoice.om_ae_principal_id}}],
            }}

    def _get_invoice_node(self, vals):
        # EXTENDS account.edi.xml.ubl_20
        document_node = super()._get_invoice_node(vals)
        invoice = vals['invoice']
        if vals['document_type'] == 'credit_note' and (invoice.om_ae_export or invoice.om_ae_ecommerce):
            # IBR-142-AE / IBR-152-AE: the delivery address is also given on these credit notes.
            self._add_invoice_delivery_nodes(document_node, vals)
        if self._om_ae_is_out_of_scope_document({**vals, 'document_node': document_node}):
            # 480 invoice out of scope of tax / 81 credit note related to goods or services.
            if vals['document_type'] == 'invoice':
                document_node['cbc:InvoiceTypeCode'] = {'_text': 480}
            elif vals['document_type'] == 'credit_note':
                document_node['cbc:CreditNoteTypeCode'] = {'_text': 81}
        return document_node

    # -------------------------------------------------------------------------
    # EXPORT: parties
    # -------------------------------------------------------------------------

    def _ubl_get_partner_address_node(self, vals, partner):
        # EXTENDS account.edi.ubl_pint
        node = super()._ubl_get_partner_address_node(vals, partner)
        if partner.country_id.code == 'AE':
            node['cbc:CountrySubentity'] = {'_text': AE_EMIRATE_CODES.get(partner.state_id.code)}
        return node

    def _ubl_add_accounting_supplier_party_endpoint_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_accounting_supplier_party_endpoint_id_node(vals)
        if tin := self._om_ae_tin(vals['party_vals']['partner']):
            vals['party_node']['cbc:EndpointID'] = {'_text': tin, 'schemeID': AE_ENDPOINT_SCHEME}

    def _ubl_add_accounting_customer_party_endpoint_id_node(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_accounting_customer_party_endpoint_id_node(vals)
        invoice = vals.get('invoice')
        if not invoice:
            return
        partner = vals['party_vals']['partner']
        endpoint = None
        if invoice.om_ae_deemed_supply:
            endpoint = AE_ENDPOINT_DEEMED_SUPPLY
        elif tin := self._om_ae_tin(partner):
            endpoint = tin
        elif invoice.om_ae_export:
            if vals['party_node']['cbc:EndpointID'].get('_text'):
                return  # the buyer's own Peppol address
            endpoint = AE_ENDPOINT_EXPORT
        elif partner.commercial_partner_id.country_code == 'AE':
            endpoint = AE_ENDPOINT_NOT_IN_SCOPE
        if endpoint:
            vals['party_node']['cbc:EndpointID'] = {'_text': endpoint, 'schemeID': AE_ENDPOINT_SCHEME}

    def _ubl_add_party_identification_nodes(self, vals):
        # EXTENDS account.edi.ubl_pint
        super()._ubl_add_party_identification_nodes(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        if partner.country_code == 'AE' and not self._om_ae_trn(partner):
            # IBR-135-AE: a buyer without TRN is identified by its licence, Emirates ID or passport number.
            _registration_type, number = partner._om_ae_registration()
            if number:
                vals['party_node']['cac:PartyIdentification'] = [{'cbc:ID': {'_text': number}}]

    def _ubl_add_party_tax_scheme_nodes(self, vals):
        # EXTENDS account.edi.ubl_pint
        super()._ubl_add_party_tax_scheme_nodes(vals)
        partner = vals['party_vals']['partner']
        if partner.commercial_partner_id.country_code != 'AE':
            return
        if trn := self._om_ae_trn(partner):
            # IBT-031 / IBT-048: the TRN, once, with the VAT scheme.
            vals['party_node']['cac:PartyTaxScheme'] = [{
                'cbc:CompanyID': {'_text': trn},
                'cac:TaxScheme': {'cbc:ID': {'_text': 'VAT'}},
            }]
        else:
            vals['party_node']['cac:PartyTaxScheme'] = []

    def _ubl_add_accounting_supplier_party_tax_scheme_nodes(self, vals):
        # EXTENDS account.edi.ubl_pint
        super()._ubl_add_accounting_supplier_party_tax_scheme_nodes(vals)
        partner = vals['party_vals']['partner']
        if not self._om_ae_trn(partner) and (tin := self._om_ae_tin(partner)):
            # IBT-032: a seller without TRN gives its TIN, with another scheme than VAT.
            vals['party_node']['cac:PartyTaxScheme'] = [{
                'cbc:CompanyID': {'_text': tin},
                'cac:TaxScheme': {'cbc:ID': {'_text': 'TIN'}},
            }]

    def _ubl_add_party_legal_entity_nodes(self, vals):
        # EXTENDS account.edi.ubl_pint
        super()._ubl_add_party_legal_entity_nodes(vals)
        partner = vals['party_vals']['partner'].commercial_partner_id
        if partner.country_code != 'AE':
            return
        registration_type, number = partner._om_ae_registration()
        company_id_node = {'_text': number}
        if number:
            # BTAE-15/16 registration type, BTAE-12/11 issuing authority, BTAE-18/19 passport country.
            company_id_node['schemeAgencyID'] = registration_type
            if registration_type == 'PAS':
                company_id_node['schemeAgencyName'] = partner.om_ae_passport_country_id.code or None
            else:
                company_id_node['schemeAgencyName'] = partner.om_ae_issuing_authority or None
        vals['party_node']['cac:PartyLegalEntity'] = [{
            'cbc:RegistrationName': {'_text': partner.name},
            'cbc:CompanyID': company_id_node,
        }]

    # -------------------------------------------------------------------------
    # EXPORT: delivery
    # -------------------------------------------------------------------------

    def _ubl_get_delivery_node_from_delivery_address(self, vals):
        # EXTENDS account.edi.ubl
        node = super()._ubl_get_delivery_node_from_delivery_address(vals)
        invoice = vals.get('invoice')
        if invoice and invoice.invoice_incoterm_id and invoice.om_ae_export:
            # BTAE-22 incoterms
            node['cac:DeliveryTerms'] = {'cbc:ID': {'_text': invoice.invoice_incoterm_id.code, 'schemeID': 'Incoterms'}}
        return node

    # -------------------------------------------------------------------------
    # EXPORT: taxes and lines
    # -------------------------------------------------------------------------

    def _ubl_default_tax_category_grouping_key(self, base_line, tax_data, vals, currency):
        # EXTENDS account.edi.ubl
        grouping_key = super()._ubl_default_tax_category_grouping_key(base_line, tax_data, vals, currency)
        if grouping_key and grouping_key['tax_category_code'] in ('E', 'O'):
            # ALIGNED-IBRP-E-05 / IBR-121-AE / ALIGNED-IBRP-O-05: no rate for exempt and out of scope.
            grouping_key['percent'] = None
        return grouping_key

    def _ubl_get_line_item_node_classified_tax_category_node(self, vals, tax_category):
        # EXTENDS account.edi.ubl
        node = super()._ubl_get_line_item_node_classified_tax_category_node(vals, tax_category)
        if tax_category['tax_category_code'] == 'E':
            # IBR-167-AE: the exemption reason code is also given on the line.
            node['cbc:TaxExemptionReasonCode'] = {'_text': tax_category.get('tax_exemption_reason_code')}
        return node

    def _ubl_add_line_item_name_description_nodes(self, vals):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_item_name_description_nodes(vals)
        item_node = vals['item_node']
        if not item_node.get('cbc:Description') and item_node.get('cbc:Name'):
            # IBR-125-AE: the item description is required.
            item_node['cbc:Description'] = {'_text': item_node['cbc:Name']['_text']}

    def _ubl_add_line_price_node(self, vals, in_foreign_currency=True):
        # EXTENDS account.edi.ubl
        super()._ubl_add_line_price_node(vals, in_foreign_currency=in_foreign_currency)
        line_node = vals['line_node']
        price_node = line_node['cac:Price']
        price_amount = price_node['cbc:PriceAmount']
        base_line = vals['line_vals']['base_line']
        # IBR-126-AE: base quantity and gross price are required. The line discount is a line allowance,
        # so the gross price equals the net price here.
        if not price_node.get('cbc:BaseQuantity'):
            price_node['cbc:BaseQuantity'] = {
                '_text': 1,
                'unitCode': base_line['product_uom_id']._get_unece_code(),
            }
        price_node['cac:AllowanceCharge'] = {
            'cbc:ChargeIndicator': {'_text': 'false'},
            'cbc:Amount': {'_text': FloatFmt(0.0, min_dp=1), 'currencyID': price_amount['currencyID']},
            'cbc:BaseAmount': {'_text': price_amount['_text'], 'currencyID': price_amount['currencyID']},
        }
        self._om_ae_add_line_aed_amounts(vals)

    def _om_ae_add_line_aed_amounts(self, vals):
        """BTAE-10 line amount with VAT and BTAE-08 line VAT, both in AED (ItemPriceExtension)."""
        line_node = vals['line_node']
        base_line = vals['line_vals']['base_line']
        company_currency = vals['company'].currency_id
        tax_details = base_line['tax_details']
        vat_amount = sum(
            tax_data['tax_amount']
            for tax_data in tax_details['taxes_data']
            if tax_data['tax'].amount >= 0.0
        )
        line_amount = tax_details['total_excluded'] + vat_amount
        categories = {
            category['cbc:ID']['_text']
            for category in line_node.get('cac:Item', {}).get('cac:ClassifiedTaxCategory') or []
        }
        extension = {
            'cbc:Amount': {
                '_text': FloatFmt(company_currency.round(line_amount), min_dp=company_currency.decimal_places),
                'currencyID': company_currency.name,
            },
        }
        if categories != {'E'}:
            # IBR-104-AE / IBR-163-AE: the line VAT is given, except on exempt lines.
            extension['cac:TaxTotal'] = {
                'cbc:TaxAmount': {
                    '_text': FloatFmt(company_currency.round(vat_amount), min_dp=company_currency.decimal_places),
                    'currencyID': company_currency.name,
                },
            }
        line_node['cac:ItemPriceExtension'] = extension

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
        _ = self.env._
        if registration_type == 'TL' and not partner.om_ae_issuing_authority:
            return {f'ae_{role}_authority': _("Set the Licence Issuing Authority of %s.", partner.display_name)}
        if registration_type == 'PAS' and not partner.om_ae_passport_country_id:
            return {f'ae_{role}_passport': _("Set the Passport Issuing Country of %s.", partner.display_name)}
        return {}

    def _om_ae_constraints(self, invoice, vals):
        _ = self.env._
        constraints = {}
        document_node = vals['document_node']
        supplier = vals['supplier'].commercial_partner_id
        customer = vals['customer'].commercial_partner_id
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
                "Set the TRN of %s, or its 10 digit TIN as routing endpoint with the scheme 0235.", supplier.display_name)
        supplier_type, supplier_number = supplier._om_ae_registration()
        if not supplier_number:
            constraints['ae_supplier_registration'] = _(
                "Set the trade licence (or other UAE registration) of %s in its identifiers.", supplier.display_name)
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
                "%s has no TRN: set its trade licence, Emirates ID or passport number in its identifiers.",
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
        if invoice.om_ae_ecommerce or (invoice.om_ae_export and vals['delivery'].country_code != 'AE'):
            delivery = vals['delivery']
            if not delivery.street or not delivery.city or not delivery.state_id:
                constraints['ae_delivery'] = _(
                    "Set the street, city and state of the delivery address %s.", delivery.display_name)

        # Credit notes
        if is_credit_note:
            if not invoice.om_ae_credit_reason:
                constraints['ae_credit_reason'] = _("Set the Credit Note Reason of %s.", invoice.display_name)
            elif invoice.om_ae_credit_reason != 'VD' and not document_node.get('cac:BillingReference'):
                constraints['ae_credit_preceding'] = _(
                    "%s does not refer to the invoice it corrects: create it from that invoice, or use the volume "
                    "discount reason.", invoice.display_name)

        # Tax categories
        out_of_scope = self._om_ae_is_out_of_scope_document(vals)
        for line_key in ('cac:InvoiceLine', 'cac:CreditNoteLine'):
            for line_node in document_node.get(line_key) or []:
                for category in line_node['cac:Item']['cac:ClassifiedTaxCategory']:
                    code = category['cbc:ID']['_text']
                    if code not in AE_TAX_CATEGORIES:
                        constraints['ae_tax_category'] = _(
                            "Use taxes with a UAE tax category (S, Z, E, O or AE) on every line.")
                    elif code == 'AE':
                        constraints['ae_reverse_charge'] = _(
                            "Sales under the reverse charge mechanism are not supported yet.")
                    elif code == 'E' and (category.get('cbc:TaxExemptionReasonCode') or {}).get('_text') not in AE_EXEMPTION_CODES:
                        constraints['ae_exemption_reason'] = _(
                            "Set a UAE exemption reason code (DL8.46.x) on the exempt taxes.")
                    elif code == 'S' and out_of_scope:
                        constraints['ae_out_of_scope'] = _(
                            "A company without TRN cannot charge VAT in the e-invoice.")
                    elif code == 'S' and invoice.currency_id.compare_amounts(category['cbc:Percent']['_text'] or 0.0, 5.0) != 0:
                        constraints['ae_standard_rate'] = _("The standard VAT rate must be 5%.")
        return constraints
