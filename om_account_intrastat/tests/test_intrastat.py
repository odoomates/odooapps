import base64
import csv
import io

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestIntrastat(AccountTestInvoicingCommon):
    country_code = 'FR'
    chart_template = 'generic_coa'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.om_intrastat_transport_mode = '3'
        ref = cls.env.ref
        cls.code_laptop = ref('om_account_intrastat.code_84713000')
        cls.code_coffee = ref('om_account_intrastat.code_09012100')
        cls.code_bikes = ref('om_account_intrastat.code_87120030')
        cls.customer_de = cls.env['res.partner'].create({
            'name': 'Berlin GmbH', 'country_id': ref('base.de').id, 'vat': 'DE123456788'})
        cls.customer_gr = cls.env['res.partner'].create({'name': 'Athens AE', 'country_id': ref('base.gr').id})
        cls.customer_us = cls.env['res.partner'].create({'name': 'Boston Inc', 'country_id': ref('base.us').id})
        cls.customer_fr = cls.env['res.partner'].create({'name': 'Lyon SARL', 'country_id': ref('base.fr').id})
        cls.customer_canary = cls.env['res.partner'].create({
            'name': 'Las Palmas SL', 'country_id': ref('base.es').id, 'state_id': ref('base.state_es_gc').id})
        cls.vendor_be = cls.env['res.partner'].create({
            'name': 'Gent BV', 'country_id': ref('base.be').id, 'vat': 'BE0477472701'})
        cls.laptop = cls._create_product(
            name='Laptop', type='consu', lst_price=1000.0, weight=2.0, om_intrastat_code_id=cls.code_laptop.id,
            om_intrastat_origin_country_id=ref('base.cn').id)
        cls.coffee = cls._create_product(
            name='Coffee', type='consu', lst_price=10.0, om_intrastat_net_weight=0.25,
            om_intrastat_code_id=cls.code_coffee.id)
        category = cls.env['product.category'].create({
            'name': 'Bikes', 'om_intrastat_code_id': cls.code_bikes.id})
        cls.bike = cls._create_product(name='Bike', type='consu', lst_price=300.0, weight=12.0,
                                       categ_id=category.id)
        cls.no_code = cls._create_product(name='Gadget', type='consu', lst_price=5.0, weight=0.1, categ_id=False)
        cls.service = cls._create_product(name='Installation', type='service', lst_price=80.0)

    @classmethod
    def _invoice(cls, move_type, partner, lines, date='2026-11-10', post=True, **values):
        move = cls.env['account.move'].create({
            'move_type': move_type,
            'partner_id': partner.id,
            'invoice_date': date,
            'date': date,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'quantity': quantity, 'price_unit': price, 'tax_ids': [Command.clear()],
                **({'product_uom_id': uom.id} if uom else {}),
            }) for product, quantity, price, uom in [(*line, None)[:4] for line in lines]],
            **values,
        })
        if post:
            move.action_post()
        return move

    def _declaration(self, flow='dispatch', month='11', year=2026):
        declaration = self.env['om.intrastat.declaration'].create({
            'company_id': self.company.id, 'flow': flow, 'month': month, 'year': year})
        declaration.action_compute()
        return declaration

    def test_dispatch_grouping(self):
        """ Invoice lines with the same Intrastat data make one line; other codes or natures their own. """
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 2, 900.0), (self.coffee, 10, 8.0)])
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 1, 950.0)])
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 1, 700.0)],
                      om_intrastat_transaction_id=self.env.ref('om_account_intrastat.transaction_12').id)
        declaration = self._declaration()
        self.assertEqual(len(declaration.line_ids), 3)
        laptops = declaration.line_ids.filtered(
            lambda line: line.code_id == self.code_laptop and line.transaction_id.code == '11')
        self.assertEqual(len(laptops.move_line_ids), 2)
        self.assertAlmostEqual(laptops.value, 2750.0)
        self.assertAlmostEqual(laptops.statistical_value, 2750.0)
        self.assertAlmostEqual(laptops.net_mass, 6.0)
        self.assertAlmostEqual(laptops.supplementary_units, 3.0)
        self.assertEqual(laptops.country_id, self.env.ref('base.de'))
        self.assertEqual(laptops.origin_country_id, self.env.ref('base.cn'))
        self.assertEqual(laptops.partner_vat, 'DE123456788')
        self.assertEqual(laptops.transport_mode, '3')
        coffee = declaration.line_ids.filtered(lambda line: line.code_id == self.code_coffee)
        self.assertAlmostEqual(coffee.net_mass, 2.5)
        self.assertFalse(coffee.supplementary_units, "the code has no supplementary unit")
        self.assertAlmostEqual(declaration.total_value, 2750.0 + 80.0 + 700.0)
        self.assertFalse(self._declaration(flow='arrival').line_ids)

    def test_eu_filter(self):
        """ Only goods traded with partners in other member states are declared. """
        self._invoice('out_invoice', self.customer_us, [(self.laptop, 1, 900.0)])
        self._invoice('out_invoice', self.customer_fr, [(self.laptop, 1, 900.0)])
        self._invoice('out_invoice', self.customer_canary, [(self.laptop, 1, 900.0)])
        self._invoice('out_invoice', self.customer_de, [(self.service, 1, 80.0)])
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 1, 900.0)], post=False)
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 1, 900.0)], date='2026-10-31')
        declaration = self._declaration()
        self.assertFalse(declaration.line_ids)
        self.assertFalse(declaration.missing_line_ids)
        # the delivery address decides the member state of a customer invoice
        delivery = self.env['res.partner'].create({
            'name': 'Berlin warehouse', 'type': 'delivery', 'parent_id': self.customer_fr.id,
            'country_id': self.env.ref('base.de').id})
        self._invoice('out_invoice', self.customer_fr, [(self.laptop, 1, 900.0)],
                      partner_shipping_id=delivery.id)
        declaration.action_compute()
        self.assertEqual(declaration.line_ids.country_id, self.env.ref('base.de'))

    def test_arrival(self):
        bill = self._invoice('in_invoice', self.vendor_be, [(self.bike, 4, 250.0), (self.laptop, 1, 800.0)])
        bill.invoice_line_ids[1].om_intrastat_origin_country_id = self.env.ref('base.tw')
        declaration = self._declaration(flow='arrival')
        self.assertEqual(len(declaration.line_ids), 2)
        bikes = declaration.line_ids.filtered(lambda line: line.code_id == self.code_bikes)
        self.assertAlmostEqual(bikes.value, 1000.0, msg="the code comes from the product category")
        self.assertAlmostEqual(bikes.net_mass, 48.0)
        self.assertFalse(bikes.partner_vat, "the partner VAT is declared on dispatches only")
        laptop = declaration.line_ids - bikes
        self.assertEqual(laptop.origin_country_id, self.env.ref('base.tw'), "the invoice line wins")
        self.assertFalse(self._declaration().line_ids)

    def test_missing_code_and_uom(self):
        self._invoice('out_invoice', self.customer_de, [
            (self.no_code, 3, 5.0), (self.coffee, 2, 100.0, self.env.ref('uom.product_uom_dozen'))])
        declaration = self._declaration()
        self.assertEqual(declaration.missing_line_ids.product_id, self.no_code)
        self.assertIn('without a commodity code', declaration.issues)
        self.assertAlmostEqual(declaration.line_ids.net_mass, 6.0, msg="2 dozen of 0.25 kg")

    def test_credit_note_deducted(self):
        """ Default: a credit note lowers the flow of its invoice in the month of the credit note. """
        invoice = self._invoice('out_invoice', self.customer_de, [(self.laptop, 3, 900.0)])
        refund = invoice._reverse_moves([{'invoice_date': '2026-11-20', 'date': '2026-11-20'}])
        refund.invoice_line_ids.quantity = 1
        refund.action_post()
        declaration = self._declaration()
        self.assertEqual(len(declaration.line_ids), 1)
        self.assertAlmostEqual(declaration.line_ids.value, 1800.0)
        self.assertAlmostEqual(declaration.line_ids.net_mass, 4.0)
        self.assertAlmostEqual(declaration.line_ids.supplementary_units, 2.0)
        self.assertFalse(self._declaration(flow='arrival').line_ids)
        # a credit note larger than the invoices of the month is reported
        self._invoice('out_refund', self.customer_de, [(self.coffee, 10, 8.0)])
        declaration.action_compute()
        coffee = declaration.line_ids.filtered(lambda line: line.code_id == self.code_coffee)
        self.assertAlmostEqual(coffee.value, -80.0)
        self.assertAlmostEqual(coffee.net_mass, -2.5)
        self.assertIn('value of zero or less', declaration.issues)

    def test_credit_note_as_return(self):
        self.company.om_intrastat_credit_note_mode = 'return'
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 3, 900.0)])
        self._invoice('out_refund', self.customer_de, [(self.laptop, 1, 900.0)])
        self._invoice('in_refund', self.vendor_be, [(self.bike, 1, 250.0)])
        dispatch = self._declaration()
        arrival = self._declaration(flow='arrival')
        self.assertEqual(len(dispatch.line_ids), 2)
        sold = dispatch.line_ids.filtered(lambda line: line.code_id == self.code_laptop)
        self.assertAlmostEqual(sold.value, 2700.0)
        returned_to_vendor = dispatch.line_ids - sold
        self.assertEqual(returned_to_vendor.transaction_id.code, '21')
        self.assertAlmostEqual(returned_to_vendor.value, 250.0)
        self.assertAlmostEqual(returned_to_vendor.net_mass, 12.0)
        self.assertEqual(arrival.line_ids.transaction_id.code, '21')
        self.assertAlmostEqual(arrival.line_ids.value, 900.0)
        self.assertAlmostEqual(arrival.line_ids.net_mass, 2.0)

    def test_credit_note_excluded(self):
        self.company.om_intrastat_credit_note_mode = 'exclude'
        self._invoice('out_invoice', self.customer_de, [(self.laptop, 3, 900.0)])
        self._invoice('out_refund', self.customer_de, [(self.laptop, 1, 900.0)])
        declaration = self._declaration()
        self.assertAlmostEqual(declaration.line_ids.value, 2700.0)
        self.assertFalse(self._declaration(flow='arrival').line_ids)
        # one credit note left out by hand in the default mode
        self.company.om_intrastat_credit_note_mode = 'negative'
        self._invoice('out_refund', self.customer_de, [(self.laptop, 1, 100.0)], om_intrastat_exclude=True)
        declaration.action_compute()
        self.assertAlmostEqual(declaration.line_ids.value, 1800.0)

    def test_export_and_lock(self):
        self._invoice('out_invoice', self.customer_gr, [(self.coffee, 1, 10.4), (self.laptop, 1, 1000.0)])
        declaration = self._declaration()
        laptop = declaration.line_ids.filtered(lambda line: line.code_id == self.code_laptop)
        laptop.statistical_value = 1050.0  # edited before the export
        declaration.export_format = 'csv'
        action = declaration.action_export()
        attachment = self.env['ir.attachment'].search(
            [('res_model', '=', declaration._name), ('res_id', '=', declaration.id)])
        self.assertIn(str(attachment.id), action['url'])
        self.assertEqual(attachment.name, 'intrastat_dispatch_2026_11.csv')
        rows = list(csv.reader(io.StringIO(attachment.raw.content.decode()), delimiter=';'))
        header = rows[0]
        rows = {row[header.index('Commodity Code')]: dict(zip(header, row)) for row in rows[1:]}
        self.assertEqual(rows['09012100']['Partner Country'], 'EL', "Greece is EL in Intrastat")
        self.assertEqual(rows['09012100']['Net Mass (kg)'], '1', "under one kilogram counts as 1")
        self.assertEqual(rows['09012100']['Invoiced Value'], '10')
        self.assertEqual(rows['09012100']['Supplementary Units'], '')
        self.assertEqual(rows['84713000']['Statistical Value'], '1050')
        self.assertEqual(rows['84713000']['Supplementary Units'], '1')
        self.assertEqual(rows['84713000']['Country of Origin'], 'CN')
        declaration.export_format = 'xlsx'
        declaration.action_export()
        self.assertEqual(len(declaration.message_ids.attachment_ids), 2)
        declaration.action_done()
        with self.assertRaises(UserError):
            laptop.value = 1.0
        with self.assertRaises(UserError):
            declaration.action_compute()
        declaration.action_draft()
        laptop.value = 1.0

    def test_export_format_registry(self):
        declaration = self.env['om.intrastat.declaration'].create({'company_id': self.company.id})
        self.assertEqual([key for key, _label in declaration._om_intrastat_export_formats()], ['xlsx', 'csv'])
        with self.assertRaises(UserError):
            declaration.action_export()  # nothing to export yet

    def test_code_import(self):
        content = (
            "CN code;Description;Supplementary unit\n"
            "8471 30 00;Laptops (2027);p/st\n"
            "0901.21.00;Coffee, roasted;-\n"
            "9101100;Ginger, neither crushed nor ground;\n"
            "84;Chapter line;\n"
        ).encode()
        wizard = self.env['om.intrastat.code.import'].create({
            'file': base64.b64encode(content).decode(), 'filename': 'cn2027.csv', 'archive_missing': True})
        wizard.action_import()
        Code = self.env['om.intrastat.code'].with_context(active_test=False)
        self.assertEqual(self.code_laptop.name, 'Laptops (2027)')
        ginger = Code.search([('code', '=', '09101100')])
        self.assertEqual(ginger.name, 'Ginger, neither crushed nor ground',
                         "the leading zero lost by a spreadsheet is restored")
        self.assertFalse(self.code_coffee.supplementary_unit)
        self.assertFalse(self.code_bikes.active, "codes not in the yearly list are archived")
        self.assertTrue(self.code_laptop.active)
