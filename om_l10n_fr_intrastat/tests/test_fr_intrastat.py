from unittest.mock import patch

from lxml import etree

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_fr_intrastat.models.regime import department_from_zip, fr_regime, normalize_vat


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestFrIntrastat(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('fr')
    @AccountTestInvoicingCommon.setup_chart_template('fr_comp')
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.company = cls.company_data['company']
        cls.company.write({
            'name': 'Cycles du Rhône SAS', 'street': '12 rue Garibaldi', 'zip': '69006', 'city': 'Lyon',
            'country_id': ref('base.fr').id, 'vat': 'FR44732829320', 'l10n_fr_siret': '73282932000074',
            'om_intrastat_transport_mode': '3', 'om_fr_intrastat_approval': 'D090',
        })
        cls.year = cls.env['om.l10n.fr.intrastat.year'].create({
            'company_id': cls.company.id, 'year': 2026, 'survey_arrival': True, 'survey_dispatch': True})
        cls.code_bikes = ref('om_account_intrastat.code_87120030')
        cls.code_laptop = ref('om_account_intrastat.code_84713000')
        Partner = cls.env['res.partner']
        cls.customer_de = Partner.create({'name': 'Berlin GmbH', 'country_id': ref('base.de').id,
                                          'vat': 'DE123456788', 'is_company': True})
        cls.customer_gr = Partner.create({'name': 'Athens AE', 'country_id': ref('base.gr').id,
                                          'vat': 'EL094259216', 'is_company': True})
        cls.private_it = Partner.create({'name': 'Mario Rossi', 'country_id': ref('base.it').id})
        cls.vendor_be = Partner.create({'name': 'Gent BV', 'country_id': ref('base.be').id, 'vat': 'BE0477472701'})
        cls.bike = cls._create_product(
            name='Bike', type='consu', lst_price=300.0, weight=12.4, om_intrastat_code_id=cls.code_bikes.id,
            om_intrastat_origin_country_id=ref('base.fr').id)
        cls.laptop = cls._create_product(
            name='Laptop', type='consu', lst_price=1000.0, weight=0.3, om_intrastat_code_id=cls.code_laptop.id,
            om_intrastat_origin_country_id=ref('base.cn').id)

    @classmethod
    def _invoice(cls, move_type, partner, lines, date='2026-11-10', **values):
        move = cls.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'quantity': quantity, 'price_unit': price, 'tax_ids': [Command.clear()],
            }) for product, quantity, price in lines],
            **values,
        })
        move.action_post()
        return move

    def _declaration(self, flow='dispatch'):
        declaration = self.env['om.intrastat.declaration'].create({
            'company_id': self.company.id, 'flow': flow, 'month': '11', 'year': 2026})
        declaration.action_compute()
        return declaration

    def _export(self, declaration, export_format):
        declaration.export_format = export_format
        action = declaration.action_export()
        attachment = self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        return attachment, etree.fromstring(attachment.raw.content)

    def test_regime_mapping(self):
        """ Régime from the flow, the nature of transaction, the VAT number and the kind of invoice. """
        self.assertEqual(fr_regime('arrival', '11'), '11')
        self.assertEqual(fr_regime('arrival', '31'), '11', "transfer of own goods: assimilated acquisition")
        self.assertEqual(fr_regime('arrival', '21'), '19', "return of goods")
        self.assertEqual(fr_regime('arrival', '41'), '19', "goods for processing")
        self.assertEqual(fr_regime('arrival', '80'), '19')
        self.assertEqual(fr_regime('dispatch', '11', 'DE123456788'), '21')
        self.assertEqual(fr_regime('dispatch', '32', 'DE123456788'), '21')
        self.assertEqual(fr_regime('dispatch', '11', False), '29', "no VAT number: not an exempt supply")
        self.assertEqual(fr_regime('dispatch', '12', 'DE123456788'), '29', "distance sale")
        self.assertEqual(fr_regime('dispatch', '21', 'DE123456788'), '29', "return to a supplier")
        self.assertEqual(fr_regime('dispatch', '80', 'DE123456788'), '29')
        self.assertEqual(fr_regime('dispatch', '11', 'DE123456788', refund=True), '25')
        self.assertEqual(fr_regime('dispatch', '11', 'DE123456788', triangular=True), '31')
        self.assertEqual(normalize_vat('gr 094.259.216'), 'EL094259216')

    def test_dispatch_lines(self):
        """ Invoices, credit notes, triangular and private customers give their own régimes. """
        invoice = self._invoice('out_invoice', self.customer_de, [(self.bike, 10, 300.0)])
        self._invoice('out_invoice', self.private_it, [(self.bike, 1, 400.0)],
                      om_intrastat_transaction_id=self.env.ref('om_account_intrastat.transaction_12').id)
        self._invoice('out_invoice', self.customer_gr, [(self.laptop, 2, 900.0)], om_fr_intrastat_triangular=True)
        refund = invoice._reverse_moves([{'invoice_date': '2026-11-20', 'date': '2026-11-20'}])
        refund.invoice_line_ids.write({'quantity': 1, 'price_unit': 100.0})
        refund.action_post()
        declaration = self._declaration()
        by_regime = {line.om_fr_regime: line for line in declaration.line_ids}
        self.assertEqual(set(by_regime), {'21', '25', '29', '31'})
        self.assertAlmostEqual(by_regime['21'].value, 3000.0, msg="the credit note is not deducted from 21")
        self.assertAlmostEqual(by_regime['25'].value, 100.0, msg="the credit note is positive in régime 25")
        self.assertAlmostEqual(by_regime['25'].net_mass, 12.4)
        self.assertEqual(by_regime['29'].country_id, self.env.ref('base.it'))
        self.assertEqual(by_regime['29'].partner_vat, 'QN999999999999', "private customer, nature 12")
        self.assertEqual(by_regime['31'].partner_vat, 'EL094259216')
        self.assertTrue(declaration.om_fr_vat_summary_due)
        self.assertTrue(declaration.om_fr_survey_due)
        # arrivals: credit notes are commercial adjustments, not in the survey
        bill = self._invoice('in_invoice', self.vendor_be, [(self.laptop, 5, 500.0)])
        bill_refund = bill._reverse_moves([{'invoice_date': '2026-11-21', 'date': '2026-11-21'}])
        bill_refund.action_post()
        arrival = self._declaration('arrival')
        self.assertEqual(arrival.line_ids.om_fr_regime, '11')
        self.assertAlmostEqual(arrival.line_ids.value, 2500.0)

    def test_department(self):
        """ Invoice override, then the warehouse address, then the company region, then its postal code. """
        self.assertEqual(department_from_zip('69006'), '69')
        self.assertEqual(department_from_zip('20 000'), '20', "Corsica")
        self.assertEqual(department_from_zip('97100'), '971')
        self.assertEqual(department_from_zip('B-9000'), '')
        self._invoice('out_invoice', self.customer_de, [(self.bike, 1, 300.0)])
        self._invoice('out_invoice', self.customer_de, [(self.bike, 1, 300.0)], om_fr_intrastat_department='13')
        declaration = self._declaration()
        self.assertEqual(set(declaration.line_ids.mapped('region')), {'69', '13'})
        self.company.om_intrastat_region = '38'
        declaration.action_compute()
        self.assertEqual(set(declaration.line_ids.mapped('region')), {'38', '13'})
        warehouse = self.env['res.partner'].create({
            'name': 'Entrepôt Lille', 'zip': '59000', 'country_id': self.env.ref('base.fr').id})
        Declaration = type(self.env['om.intrastat.declaration'])
        with patch.object(Declaration, '_om_fr_department_address', lambda self, aml: warehouse):
            declaration.action_compute()
        self.assertEqual(set(declaration.line_ids.mapped('region')), {'59', '13'})

    def test_survey_file(self):
        """ XML of the statistical survey: envelope, identifiers, rounded items, only régimes 21/29. """
        self._invoice('out_invoice', self.customer_de, [(self.bike, 10, 300.4), (self.laptop, 1, 1000.0)])
        self._invoice('out_invoice', self.customer_de, [(self.bike, 1, 50.0)],
                      invoice_incoterm_id=self.env.ref('account.incoterm_DAP').id)
        self._invoice('out_invoice', self.customer_gr, [(self.laptop, 1, 900.0)], om_fr_intrastat_triangular=True)
        declaration = self._declaration()
        attachment, root = self._export(declaration, 'fr_debweb_survey')
        self.assertTrue(attachment.name.startswith('deb_emebi_dispatch_2026_11'))
        self.assertEqual(root.findtext('Envelope/envelopeId'), 'D090')
        party = root.find('Envelope/Party')
        self.assertEqual((party.get('partyType'), party.get('partyRole')), ('PSI', 'sender'))
        self.assertEqual(party.findtext('partyId'), 'FR4473282932000074')
        self.assertEqual(len(party.findtext('partyName')), 14)
        decl = root.find('Envelope/Declaration')
        self.assertEqual(len(decl.findtext('declarationId')), 6)
        self.assertEqual(decl.findtext('referencePeriod'), '2026-11')
        self.assertEqual(decl.findtext('PSIId'), 'FR4473282932000074')
        self.assertEqual(decl.findtext('Function/functionCode'), 'O')
        self.assertEqual(decl.findtext('declarationTypeCode'), '1')
        self.assertEqual(decl.findtext('flowCode'), 'D')
        items = decl.findall('Item')
        self.assertEqual(len(items), 2, "the incoterm does not split lines; régime 31 is not in the survey")
        bikes = next(item for item in items if item.findtext('CN8/CN8Code') == '87120030')
        self.assertEqual([child.tag for child in bikes], [
            'itemNumber', 'CN8', 'MSConsDestCode', 'countryOfOriginCode', 'netMass', 'quantityInSU', 'invoicedAmount',
            'partnerId', 'statisticalProcedureCode', 'NatureOfTransaction', 'modeOfTransportCode', 'regionCode'])
        self.assertEqual(bikes.findtext('invoicedAmount'), '3054', "3004 + 50, rounded")
        self.assertEqual(bikes.findtext('netMass'), '136', "11 x 12.4 kg")
        self.assertEqual(bikes.findtext('quantityInSU'), '11')
        self.assertEqual(bikes.findtext('MSConsDestCode'), 'DE')
        self.assertEqual(bikes.findtext('countryOfOriginCode'), 'FR')
        self.assertEqual(bikes.findtext('partnerId'), 'DE123456788')
        self.assertEqual(bikes.findtext('statisticalProcedureCode'), '21')
        self.assertEqual(bikes.findtext('NatureOfTransaction/natureOfTransactionACode'), '1')
        self.assertEqual(bikes.findtext('NatureOfTransaction/natureOfTransactionBCode'), '1')
        self.assertEqual(bikes.findtext('modeOfTransportCode'), '3')
        self.assertEqual(bikes.findtext('regionCode'), '69')
        laptop = next(item for item in items if item.findtext('CN8/CN8Code') == '84713000')
        self.assertEqual(laptop.findtext('netMass'), '0', "under 500 g the mass is 0")
        self.assertIn(attachment, declaration.message_ids.attachment_ids)

    def test_vat_summary_file(self):
        """ VAT summary statement: régimes 21, 25, 26, 31 by customer VAT number, no statistical data. """
        invoice = self._invoice('out_invoice', self.customer_de, [(self.bike, 10, 300.0)])
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 1, 1000.0)])
        refund = invoice._reverse_moves([{'invoice_date': '2026-11-20', 'date': '2026-11-20'}])
        refund.invoice_line_ids.write({'quantity': 1, 'price_unit': 100.0})
        refund.action_post()
        self._invoice('out_invoice', self.customer_de, [(self.bike, 1, 40.0)], om_fr_intrastat_regime='26')
        self._invoice('out_invoice', self.customer_gr, [(self.laptop, 2, 900.0)], om_fr_intrastat_triangular=True)
        self._invoice('out_invoice', self.private_it, [(self.bike, 1, 400.0)],
                      om_intrastat_transaction_id=self.env.ref('om_account_intrastat.transaction_12').id)
        declaration = self._declaration()
        dummy, root = self._export(declaration, 'fr_debweb_vat')
        decl = root.find('Envelope/Declaration')
        self.assertEqual(decl.findtext('declarationTypeCode'), '4')
        rows = [(item.findtext('partnerId'), item.findtext('statisticalProcedureCode'),
                 item.findtext('invoicedAmount')) for item in decl.findall('Item')]
        self.assertEqual(rows, [
            ('DE123456788', '21', '4000'),
            ('DE123456788', '25', '100'),
            ('DE123456788', '26', '40'),
            ('EL094259216', '31', '1800'),
        ], "one row per customer and régime; the private customer (29) is not listed")
        self.assertIsNone(decl.find('Item/CN8'))
        self.assertIsNone(decl.find('Item/netMass'))
        # a missing customer VAT number blocks the statement
        self.customer_de.vat = False
        declaration.action_compute()
        with self.assertRaisesRegex(UserError, 'VAT number of the customer'):
            self._export(declaration, 'fr_debweb_vat')
        # arrivals have no VAT summary statement
        self._invoice('in_invoice', self.vendor_be, [(self.laptop, 1, 500.0)])
        with self.assertRaisesRegex(UserError, 'dispatches only'):
            self._export(self._declaration('arrival'), 'fr_debweb_vat')

    def test_threshold_and_survey(self):
        """ Without the survey ticked the survey file is refused; above the threshold the declaration warns. """
        self.year.write({'survey_arrival': False, 'threshold_arrival': 1000.0})
        self._invoice('in_invoice', self.vendor_be, [(self.laptop, 1, 800.0)])
        arrival = self._declaration('arrival')
        self.assertFalse(arrival.om_fr_survey_due)
        self.assertNotIn('lettre-avis', arrival.issues)
        self.assertFalse(self.year.above_arrival)
        with self.assertRaisesRegex(UserError, 'not in the statistical survey'):
            self._export(arrival, 'fr_debweb_survey')
        self._invoice('in_invoice', self.vendor_be, [(self.laptop, 1, 700.0)], date='2026-11-15')
        arrival.action_compute()
        self.year.invalidate_recordset(['value_arrival', 'above_arrival'])
        self.assertAlmostEqual(self.year.value_arrival, 1500.0)
        self.assertTrue(self.year.above_arrival)
        self.assertIn('lettre-avis', arrival.issues)
        self.year.survey_arrival = True
        dummy, root = self._export(arrival, 'fr_debweb_survey')
        self.assertEqual(root.findtext('Envelope/Declaration/flowCode'), 'A')
        item = root.find('Envelope/Declaration/Item')
        self.assertEqual(item.findtext('statisticalProcedureCode'), '11')
        self.assertIsNone(item.find('partnerId'), "no customer VAT number on arrivals")
        # no year at all: the declaration says so
        self.year.unlink()
        arrival.invalidate_recordset(['issues'])
        self.assertIn('French EMEBI year', arrival.issues)

    def test_declarant_checks(self):
        """ The envelope data are checked before any French file; an agent sends under its own identifiers. """
        self._invoice('out_invoice', self.customer_de, [(self.bike, 1, 300.0)])
        declaration = self._declaration()
        self.company.write({'om_fr_intrastat_approval': False, 'l10n_fr_siret': '40483304800022'})
        with self.assertRaises(UserError) as error:
            self._export(declaration, 'fr_debweb_survey')
        self.assertIn('approval number', str(error.exception))
        self.assertIn('SIREN', str(error.exception))
        self.company.write({'om_fr_intrastat_approval': 'D090', 'l10n_fr_siret': '73282932000074',
                            'om_fr_intrastat_declarant': 'agent'})
        with self.assertRaisesRegex(UserError, 'agent'):
            self._export(declaration, 'fr_debweb_survey')
        agent = self.env['res.partner'].create({
            'name': 'Transit Express', 'vat': 'FR83404833048', 'l10n_fr_siret': '40483304800022',
            'country_id': self.env.ref('base.fr').id, 'is_company': True})
        self.company.om_fr_intrastat_agent_id = agent
        dummy, root = self._export(declaration, 'fr_debweb_survey')
        party = root.find('Envelope/Party')
        self.assertEqual(party.get('partyType'), 'TDP')
        self.assertEqual(party.findtext('partyId'), 'FR8340483304800022')
        self.assertEqual(root.findtext('Envelope/Declaration/PSIId'), 'FR4473282932000074')
        # a line without country of origin or with a wrong department is refused
        declaration.line_ids.write({'origin_country_id': False, 'region': '971'})
        with self.assertRaises(UserError) as error:
            self._export(declaration, 'fr_debweb_survey')
        self.assertIn('country of origin', str(error.exception))
        self.assertIn('971', str(error.exception))

    def test_other_country_untouched(self):
        """ A company outside France keeps the generic lines and exports. """
        self.company.country_id = self.env.ref('base.be')
        self._invoice('out_invoice', self.customer_de, [(self.bike, 1, 300.0)])
        declaration = self._declaration()
        self.assertFalse(declaration.line_ids.om_fr_regime)
        self.assertFalse(declaration.om_fr_is_french)
        self.assertNotIn('fr_debweb_vat', dict(declaration._om_intrastat_export_formats()))
        with self.assertRaisesRegex(UserError, 'Unknown export format'):
            self._export(declaration, 'fr_debweb_vat')
