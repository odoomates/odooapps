from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuIntrastat(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('hu')
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        Partner = cls.env['res.partner']
        cls.company = cls.company_data['company']
        cls.company.write({
            'country_id': ref('base.hu').id, 'vat': '12345676-2-42', 'om_intrastat_credit_note_mode': 'return',
            'om_hu_intrastat_approver_id': Partner.create({
                'name': 'Kővári Ágnes', 'function': 'vezető; igazgató', 'phone': '+36 1 111 1111'}).id,
        })
        cls.partner_de = Partner.create({'name': 'Berlin GmbH', 'country_id': ref('base.de').id, 'vat': 'DE123456788'})
        cls.partner_gr = Partner.create({'name': 'Athens AE', 'country_id': ref('base.gr').id})
        cls.bike = cls._create_product(
            name='Bike', type='consu', weight=12.4, om_intrastat_origin_country_id=ref('base.hu').id,
            om_intrastat_code_id=ref('om_account_intrastat.code_87120030').id)
        cls.part = cls._create_product(
            name='Part', type='consu', weight=0.05, om_intrastat_origin_country_id=ref('base.tw').id,
            om_intrastat_code_id=cls.env['om.intrastat.code'].create({'code': '8714 9999'}).id)

    def invoice(self, move_type, partner, lines, **values):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': '2026-11-10', 'date': '2026-11-10',
            'currency_id': self.company.currency_id.id,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'quantity': quantity, 'price_unit': price, 'tax_ids': [Command.clear()],
            }) for product, quantity, price in lines], **values})
        move.action_post()
        return move

    def declaration(self, flow='dispatch'):
        declaration = self.env['om.intrastat.declaration'].create({
            'company_id': self.company.id, 'flow': flow, 'month': '11', 'year': 2026, 'export_format': 'hu_csv'})
        declaration.action_compute()
        return declaration

    def export(self, declaration):
        filename, content = declaration._om_intrastat_export_hu_csv()
        return filename, content.decode('cp1250').split('\r\n')

    def test_dispatches(self):
        self.invoice('out_invoice', self.partner_de, [(self.bike, 2, 100000.4), (self.part, 3, 500)],
                     om_intrastat_transport_mode='3')
        self.invoice('out_invoice', self.partner_de, [(self.bike, 1, 90000)], om_intrastat_transport_mode='1')
        declaration = self.declaration()
        self.assertEqual(declaration.om_hu_due_date, date(2026, 12, 15))
        filename, lines = self.export(declaration)
        self.assertRegex(filename, r'^adat_2010_26_0_[^_]+\.csv$')
        self.assertEqual(lines[:4], [
            '{fejezet;sorrend}', '0;1',
            '{MC01;M003_G;M003;MEV;MHO;JHNEV;JBEOSZTAS;JTELEFON;JEMAIL;KNEV;KTELEFON;KEMAIL;MEGJEGYZES;VGEA002}',
            '2010;12345676;12345676;26;11;Kővári Ágnes;vezető igazgató;+36 1 111 1111;;;;;;'])
        # one item for the bikes sent by road and by sea; pieces for them, the mass of the parts with three decimals
        self.assertEqual(lines[6:], [
            '{T_SORSZ;TEKOD;UKOD;RTA;SZAORSZ;KGM;KIEGME;SZAOSSZ;STAERT;PADO}',
            '00001;87120030;11;DE;HU;;3;290001;;DE123456788',
            '00002;87149999;11;DE;TW;0.15;;1500;;DE123456788', ''])

    def test_arrivals_and_statistical_value(self):
        self.company.om_hu_intrastat_value_arrival = True
        self.invoice('in_invoice', self.partner_gr, [(self.part, 100, 400)])
        lines = self.export(self.declaration('arrival'))[1]
        self.assertEqual(lines[3][:22], '2012;12345676;12345676')
        self.assertEqual(lines[7], '00001;87149999;11;GR;TW;5;;40000;40000')

    def test_private_customer_and_missing_number(self):
        invoice = self.invoice('out_invoice', self.partner_gr, [(self.part, 1, 400)])
        declaration = self.declaration()
        with self.assertRaises(UserError):
            self.export(declaration)
        invoice.om_intrastat_transaction_id = self.env.ref('om_account_intrastat.transaction_12')
        declaration.action_compute()
        self.assertEqual(self.export(declaration)[1][7], '00001;87149999;12;GR;TW;0.05;;400;;')
        # a number on the partner does not go to the questionnaire either
        self.partner_gr.vat = 'EL094259216'
        declaration.action_compute()
        self.assertEqual(declaration.line_ids.partner_vat, 'EL094259216')
        self.assertEqual(self.export(declaration)[1][7], '00001;87149999;12;GR;TW;0.05;;400;;')

    def test_return_in_the_other_flow(self):
        self.invoice('out_refund', self.partner_de, [(self.part, 40, 400)])
        self.assertFalse(self.declaration().line_ids)
        self.assertEqual(self.export(self.declaration('arrival'))[1][7], '00001;87149999;21;DE;TW;2;;16000;')
        self.company.om_intrastat_credit_note_mode = 'negative'
        self.assertIn('other flow', self.declaration_of_credit_note().issues)

    def declaration_of_credit_note(self):
        declaration = self.env['om.intrastat.declaration'].search([
            ('company_id', '=', self.company.id), ('flow', '=', 'dispatch')])
        declaration.action_compute()
        return declaration
