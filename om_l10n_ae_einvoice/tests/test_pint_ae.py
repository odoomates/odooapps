from lxml import etree

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

NS = {
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
}


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestPintAe(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls, chart_template_ref='ae'):
        super().setUpClass(chart_template_ref=chart_template_ref)
        company = cls.company_data['company']
        company.write({
            'country_id': cls.env.ref('base.ae').id,
            'vat': '100123456700003',
            'street': 'Sheikh Zayed Road 1',
            'city': 'Dubai',
            'state_id': cls.env.ref('base.state_ae_du').id,
        })
        company.partner_id.write({
            'om_ae_trade_licence': '765432',
            'om_ae_issuing_authority': 'Department of Economy and Tourism',
        })
        cls.buyer = cls.env['res.partner'].create({
            'name': 'Noor Electronics LLC',
            'is_company': True,
            'vat': '100987654300003',
            'street': 'Corniche Road 5',
            'city': 'Abu Dhabi',
            'state_id': cls.env.ref('base.state_ae_az').id,
            'country_id': cls.env.ref('base.ae').id,
            'om_ae_trade_licence': 'CN-1234567',
            'om_ae_issuing_authority': 'Abu Dhabi Department of Economic Development',
        })
        cls.shop = cls.env['res.partner'].create({
            'name': 'Small Shop Ajman',
            'is_company': True,
            'street': 'Market Street 3',
            'city': 'Ajman',
            'state_id': cls.env.ref('base.state_ae_aj').id,
            'country_id': cls.env.ref('base.ae').id,
            'om_ae_trade_licence': 'AJ-889',
            'om_ae_issuing_authority': 'Ajman Department of Economic Development',
        })
        cls.foreign = cls.env['res.partner'].create({
            'name': 'Perth Imports Pty',
            'is_company': True,
            'street': '1 Hay Street',
            'city': 'Perth',
            'state_id': cls.env['res.country.state'].search([('code', '=', 'WA'), ('country_id.code', '=', 'AU')], limit=1).id,
            'country_id': cls.env.ref('base.au').id,
        })
        chart = cls.env['account.chart.template'].with_company(company)
        cls.tax_5 = chart.ref('uae_sale_tax_5_dubai')
        cls.tax_0 = chart.ref('uae_sale_tax_0')
        cls.tax_export = chart.ref('uae_export_tax')
        cls.tax_exempt = chart.ref('uae_sale_tax_exempted')
        # The UAE chart has no out of scope tax: the user creates it with the category O.
        cls.tax_out_of_scope = cls.tax_0.copy({'name': 'Out of Scope', 'ubl_cii_tax_category_code': 'O'})
        cls.usd = cls.setup_other_currency('USD', rates=[('2026-01-01', 1 / 3.6725)])
        cls.builder = cls.env['account.edi.xml.pint_ae']

    def _invoice(self, partner, lines, move_type='out_invoice', currency=None, post=True, **values):
        move = self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': partner.id,
            'invoice_date': '2026-11-15',
            'currency_id': (currency or self.company_data['currency']).id,
            'invoice_line_ids': [
                Command.create({'name': name, 'quantity': quantity, 'price_unit': price, 'tax_ids': [Command.set(taxes.ids)]})
                for name, quantity, price, taxes in lines
            ],
            **values,
        })
        if post:
            move.action_post()
        return move

    def _export(self, move):
        xml, errors = self.builder._export_invoice(move)
        return etree.fromstring(xml), errors

    def _text(self, tree, xpath):
        return tree.findtext(xpath, namespaces=NS)

    def _values(self, tree, xpath):
        return [node.text for node in tree.xpath(xpath, namespaces=NS)]

    # -------------------------------------------------------------------------
    # Export
    # -------------------------------------------------------------------------

    def test_standard_invoice(self):
        invoice = self._invoice(self.buyer, [('Laptop', 2, 1000.0, self.tax_5), ('Book', 1, 50.0, self.tax_0)])
        tree, errors = self._export(invoice)
        self.assertFalse(errors)

        self.assertEqual(self._text(tree, 'cbc:CustomizationID'), 'urn:peppol:pint:billing-1@ae-1')
        self.assertEqual(self._text(tree, 'cbc:ProfileID'), 'urn:peppol:bis:billing')
        self.assertEqual(self._text(tree, 'cbc:ProfileExecutionID'), '00000000')
        self.assertEqual(self._text(tree, 'cbc:InvoiceTypeCode'), '380')
        self.assertEqual(self._text(tree, 'cbc:UUID'), invoice._om_ae_get_uuid())
        self.assertEqual(self._text(self._export(invoice)[0], 'cbc:UUID'), invoice._om_ae_get_uuid(), "The identifier never changes.")

        supplier = 'cac:AccountingSupplierParty/cac:Party/'
        self.assertEqual(self._text(tree, supplier + 'cbc:EndpointID'), '1001234567')
        self.assertEqual(tree.find(supplier + 'cbc:EndpointID', NS).get('schemeID'), '0235')
        self.assertEqual(self._values(tree, supplier + 'cac:PartyTaxScheme/cbc:CompanyID'), ['100123456700003'])
        self.assertEqual(self._text(tree, supplier + 'cac:PostalAddress/cbc:CountrySubentity'), 'DXB')
        legal = tree.find(supplier + 'cac:PartyLegalEntity/cbc:CompanyID', NS)
        self.assertEqual((legal.text, legal.get('schemeAgencyID'), legal.get('schemeAgencyName')),
                         ('765432', 'TL', 'Department of Economy and Tourism'))

        customer = 'cac:AccountingCustomerParty/cac:Party/'
        self.assertEqual(self._text(tree, customer + 'cbc:EndpointID'), '1009876543')
        self.assertEqual(self._text(tree, customer + 'cac:PostalAddress/cbc:CountrySubentity'), 'AUH')

        lines = tree.findall('cac:InvoiceLine', NS)
        self.assertEqual(
            [(self._text(line, 'cac:ItemPriceExtension/cbc:Amount'),
              self._text(line, 'cac:ItemPriceExtension/cac:TaxTotal/cbc:TaxAmount'),
              self._text(line, 'cac:Price/cac:AllowanceCharge/cbc:BaseAmount'),
              self._text(line, 'cac:Price/cbc:BaseQuantity')) for line in lines],
            [('2100.00', '100.00', '1000.0', '1'), ('50.00', '0.00', '50.0', '1')],
        )
        self.assertEqual(self._values(tree, 'cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID'), ['S', 'Z'])

    def test_foreign_currency_amounts_in_aed(self):
        invoice = self._invoice(self.foreign, [('Export goods', 10, 100.0, self.tax_export)], currency=self.usd,
                                invoice_incoterm_id=self.env.ref('account.incoterm_FOB').id)
        tree, errors = self._export(invoice)
        self.assertFalse(errors)
        self.assertEqual(self._text(tree, 'cac:Delivery/cac:DeliveryTerms/cbc:ID'), 'FOB')
        self.assertEqual(self._text(tree, 'cbc:ProfileExecutionID'), '00000001', "Export flag set for a foreign customer.")
        self.assertEqual(self._text(tree, 'cbc:TaxCurrencyCode'), 'AED')
        self.assertEqual(self._text(tree, 'cac:TaxExchangeRate/cbc:CalculationRate'), '3.6725')
        self.assertEqual(self._text(tree, "cac:AdditionalDocumentReference[cbc:DocumentTypeCode='aedtotal-incl-vat']/cbc:DocumentDescription"), '3672.50')
        self.assertEqual(self._text(tree, 'cac:InvoiceLine/cac:ItemPriceExtension/cbc:Amount'), '3672.50')
        self.assertEqual(tree.find('cac:InvoiceLine/cac:ItemPriceExtension/cbc:Amount', NS).get('currencyID'), 'AED')
        self.assertEqual(self._text(tree, 'cac:AccountingCustomerParty/cac:Party/cbc:EndpointID'), '9900000099')

    def test_predefined_endpoints(self):
        invoice = self._invoice(self.shop, [('Item', 1, 10.0, self.tax_5)])
        tree, errors = self._export(invoice)
        self.assertFalse(errors)
        customer = 'cac:AccountingCustomerParty/cac:Party/'
        self.assertEqual(self._text(tree, customer + 'cbc:EndpointID'), '9900000098')
        self.assertEqual(self._text(tree, customer + 'cac:PartyIdentification/cbc:ID'), 'AJ-889')

        deemed = self._invoice(self.buyer, [('Gift', 1, 10.0, self.tax_5)], om_ae_deemed_supply=True,
                               om_ae_disclosed_agent=True, om_ae_principal_id='100555555500003')
        tree, errors = self._export(deemed)
        self.assertFalse(errors)
        self.assertEqual(self._text(tree, 'cbc:ProfileExecutionID'), '01000100')
        self.assertEqual(self._text(tree, customer + 'cbc:EndpointID'), '9900000097')
        self.assertEqual(self._text(tree, 'cac:SellerSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID'), '100555555500003')

    def test_credit_note(self):
        invoice = self._invoice(self.buyer, [('Laptop', 1, 1000.0, self.tax_5)])
        reversal = self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'journal_id': invoice.journal_id.id,
            'reason': 'Returned',
        })
        credit_note = self.env['account.move'].browse(reversal.refund_moves()['res_id'])
        credit_note.action_post()

        tree, errors = self._export(credit_note)
        self.assertIn("Set the Credit Note Reason of %s." % credit_note.display_name, errors)

        credit_note.om_ae_credit_reason = 'DL8.61.1.D'
        tree, errors = self._export(credit_note)
        self.assertFalse(errors)
        self.assertEqual(self._text(tree, 'cbc:CreditNoteTypeCode'), '381')
        self.assertEqual(self._text(tree, 'cac:DiscrepancyResponse/cbc:ResponseCode'), 'DL8.61.1.D')
        self.assertEqual(self._text(tree, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID'), invoice.name)
        self.assertEqual(self._text(tree, 'cac:BillingReference/cac:InvoiceDocumentReference/cbc:IssueDate'), '2026-11-15')

        credit_note.om_ae_credit_reason = 'VD'
        tree, errors = self._export(credit_note)
        self.assertFalse(errors)
        self.assertIsNone(tree.find('cac:BillingReference', NS), "A volume discount has no preceding invoice.")

    def test_out_of_scope_document(self):
        self.tax_exempt.ubl_cii_tax_exemption_reason_code = 'DL8.46.2'
        invoice = self._invoice(self.buyer, [('Flat rent', 1, 5000.0, self.tax_exempt)])
        tree, errors = self._export(invoice)
        self.assertFalse(errors)
        self.assertEqual(self._text(tree, 'cbc:InvoiceTypeCode'), '480', "Only exempt lines: invoice out of scope of tax.")
        line = tree.find('cac:InvoiceLine', NS)
        category = 'cac:Item/cac:ClassifiedTaxCategory/'
        self.assertEqual(
            (self._text(line, category + 'cbc:ID'), self._text(line, category + 'cbc:Percent'),
             self._text(line, category + 'cbc:TaxExemptionReasonCode')),
            ('E', None, 'DL8.46.2'),
        )
        self.assertIsNone(line.find('cac:ItemPriceExtension/cac:TaxTotal', NS), "No line VAT on exempt lines.")

        self.tax_exempt.ubl_cii_tax_exemption_reason_code = False
        _tree, errors = self._export(invoice)
        self.assertIn("Set a UAE exemption reason code (DL8.46.x) on the exempt taxes.", errors)

        out_of_scope = self._invoice(self.buyer, [('Fee', 1, 100.0, self.tax_out_of_scope)])
        tree, errors = self._export(out_of_scope)
        self.assertFalse(errors)
        line = tree.find('cac:InvoiceLine', NS)
        self.assertEqual((self._text(line, category + 'cbc:ID'), self._text(line, category + 'cbc:Percent')), ('O', None))

    def test_supplier_without_trn(self):
        company_partner = self.company_data['company'].partner_id
        company_partner.write({'vat': False, 'peppol_eas': '0235', 'peppol_endpoint': '1234567890'})
        invoice = self._invoice(self.buyer, [('Service', 1, 100.0, self.tax_out_of_scope)])
        tree, errors = self._export(invoice)
        self.assertFalse(errors)
        self.assertEqual(self._text(tree, 'cbc:InvoiceTypeCode'), '480')
        supplier = 'cac:AccountingSupplierParty/cac:Party/'
        self.assertEqual(self._text(tree, supplier + 'cbc:EndpointID'), '1234567890')
        self.assertEqual(
            (self._text(tree, supplier + 'cac:PartyTaxScheme/cbc:CompanyID'),
             self._text(tree, supplier + 'cac:PartyTaxScheme/cac:TaxScheme/cbc:ID')),
            ('1234567890', 'TIN'),
        )
        _tree, errors = self._export(self._invoice(self.buyer, [('Goods', 1, 100.0, self.tax_5)]))
        self.assertIn("A company without TRN cannot charge VAT in the e-invoice.", errors)

    def test_checks(self):
        self.buyer.write({'vat': '100987654300001', 'state_id': False})
        invoice = self._invoice(self.buyer, [('Laptop', 1, 100.0, self.tax_5)], om_ae_profit_margin=True)
        _tree, errors = self._export(invoice)
        self.assertIn("The TRN of Noor Electronics LLC must have 15 digits, start with 1 and end with 03.", errors)
        self.assertIn("Set the emirate (state) of Noor Electronics LLC.", errors)
        self.assertIn("Profit margin scheme invoices are not supported yet.", errors)

        self.company_data['company'].partner_id.om_ae_trade_licence = False
        negative = self._invoice(self.shop, [('Refund', 1, -100.0, self.tax_5)], post=False)
        _tree, errors = self._export(negative)
        self.assertIn("The total of %s is negative: issue a credit note instead." % negative.display_name, errors)
        self.assertIn("Set the trade licence (or other UAE registration) of %s on the partner." % self.company_data['company'].partner_id.display_name, errors)

    # -------------------------------------------------------------------------
    # Data, files and import
    # -------------------------------------------------------------------------

    def test_tax_categories_of_the_uae_chart(self):
        self.assertEqual(
            [self.tax_5.ubl_cii_tax_category_code, self.tax_0.ubl_cii_tax_category_code,
             self.tax_export.ubl_cii_tax_category_code, self.tax_exempt.ubl_cii_tax_category_code,
             self.tax_out_of_scope.ubl_cii_tax_category_code],
            ['S', 'Z', 'Z', 'E', 'O'],
        )
        # Companies loaded before the module: filled where empty, a user's choice is kept.
        self.tax_0.ubl_cii_tax_category_code = False
        self.tax_out_of_scope.ubl_cii_tax_category_code = 'E'
        self.env['account.chart.template']._om_ae_set_tax_category_codes()
        self.assertEqual(self.tax_0.ubl_cii_tax_category_code, 'Z')
        self.assertEqual(self.tax_out_of_scope.ubl_cii_tax_category_code, 'E')

    def test_file_on_invoice_and_download(self):
        invoice_1 = self._invoice(self.buyer, [('Laptop', 1, 100.0, self.tax_5)])
        invoice_2 = self._invoice(self.buyer, [('Mouse', 1, 10.0, self.tax_5)])
        action = (invoice_1 + invoice_2).action_om_ae_pint_download()
        attachment = invoice_1.ubl_cii_xml_id
        self.assertEqual(attachment.name, invoice_1.name.replace('/', '_') + '_pint_ae.xml')
        self.assertEqual(
            action['url'],
            f'/account/export_zip_documents?ids={attachment.id}&ids={invoice_2.ubl_cii_xml_id.id}&filename=pint_ae.zip',
        )

        action = invoice_1.action_om_ae_pint_download()
        self.assertEqual(action['url'], f'/web/content/{attachment.id}?download=true')
        self.assertEqual(invoice_1.ubl_cii_xml_id, attachment, "The file handed over is kept.")

        draft = self._invoice(self.buyer, [('Desk', 1, 10.0, self.tax_5)], post=False)
        with self.assertRaisesRegex(UserError, 'only posted customer invoices'):
            draft.action_om_ae_pint_download()

    def test_import_pint_ae_file(self):
        invoice = self._invoice(self.buyer, [('Laptop', 2, 1000.0, self.tax_5)])
        xml, _errors = self.builder._export_invoice(invoice)
        attachment = self.env['ir.attachment'].create({'name': 'invoice.xml', 'raw': xml, 'mimetype': 'application/xml'})
        self.assertEqual(
            self.env['account.move']._get_ubl_cii_builder_from_xml_tree(etree.fromstring(xml)),
            self.builder,
        )
        bill = self.company_data['default_journal_purchase'] \
            .with_context(default_move_type='in_invoice') \
            ._create_document_from_attachment(attachment.ids)
        self.assertRecordValues(bill, [{
            'move_type': 'in_invoice',
            'ref': invoice.name,
            'amount_untaxed': 2000.0,
            'amount_tax': 100.0,
            'amount_total': 2100.0,
        }])

    def test_suggested_format(self):
        self.assertEqual(self.buyer.ubl_cii_format, 'pint_ae')
        self.assertEqual(self.buyer._get_edi_builder(), self.builder)
        self.assertFalse(self.shop.ubl_cii_format, "Not for customers without TRN.")
        self.assertEqual(self.buyer._om_ae_registration(), ('TL', 'CN-1234567'))
