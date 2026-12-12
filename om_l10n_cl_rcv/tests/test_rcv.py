from datetime import date, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_cl_rcv.models.rcv_line import normalize_folio

# a synthetic purchase register in the layout of the SII download, with fake RUTs
PURCHASES = """Nro;Tipo Doc;Tipo Compra;RUT Proveedor;Razon Social;Folio;Fecha Docto;Fecha Recepcion;Fecha Acuse;\
Monto Exento;Monto Neto;Monto IVA Recuperable;Monto Iva No Recuperable;Codigo IVA No Rec.;Monto Total;\
Monto Neto Activo Fijo;IVA Activo Fijo;IVA uso Comun
1;33;Del Giro;96790240-3;Ferretería Norte Ltda;1001;05/11/2026;06/11/2026 10:15:00;;0;100000;19000;0;;119000;0;0;0
2;33;Del Giro;96790240-3;Ferretería Norte Ltda;1002;07/11/2026;08/11/2026 09:00:00;;0;200000;38000;0;;238000;0;0;0
3;33;Del Giro;44444444-4;Proveedor Fantasma SpA;77;09/11/2026;10/11/2026;;0;50000;0;0;;59500;0;0;9500
"""
PENDING = """Nro;Tipo Doc;Tipo Compra;RUT Proveedor;Razon Social;Folio;Fecha Docto;Fecha Recepcion;Monto Exento;\
Monto Neto;Monto IVA Recuperable;Monto Total
1;33;Del Giro;33333333-3;Servicios Sur Ltda;55;20/11/2026;25/11/2026 12:00:00;0;10000;1900;11900
"""
SALES = """Nro;Tipo Doc;Tipo Venta;Rut cliente;Razon Social;Folio;Fecha Docto;Fecha Recepcion;Fecha Acuse Recibo;\
Fecha Reclamo;Monto Exento;Monto Neto;Monto IVA;Monto total;Total Documentos
1;33;Del Giro;77777777-7;Viña Sur SpA;501;03/11/2026;03/11/2026;;;0;300000;57000;357000;
2;39;Del Giro;;;0;30/11/2026;30/11/2026;;;0;84034;15966;100000;12
"""


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestRcv(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cl')
    @AccountTestInvoicingCommon.setup_chart_template('cl')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.vat = '76086428-5'
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        country = cls.env.ref('base.cl').id
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Ferretería Norte Ltda', 'vat': '96790240-3', 'country_id': country,
            'l10n_cl_sii_taxpayer_type': '1', 'l10n_cl_activity_description': 'Ferretería'})
        cls.customer = cls.env['res.partner'].create({
            'name': 'Viña Sur SpA', 'vat': '77777777-7', 'country_id': country,
            'l10n_cl_sii_taxpayer_type': '1', 'l10n_cl_activity_description': 'Vinos'})
        cls.invoice_type = cls.env.ref('l10n_cl.dc_a_f_dte')
        cls.boleta_type = cls.env.ref('l10n_cl.dc_b_f_dte')

    def bill(self, folio, amount, day='2026-11-05'):
        move = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.vendor.id, 'invoice_date': fields.Date.to_date(day),
            'journal_id': self.company_data['default_journal_purchase'].id,
            'l10n_latam_document_type_id': self.invoice_type.id, 'l10n_latam_document_number': folio,
            'invoice_line_ids': [Command.create({
                'name': 'Pernos', 'quantity': 1, 'price_unit': amount,
                'tax_ids': [Command.set(self.chart.ref('OTAX_19').ids)]})],
        })
        move.action_post()
        return move

    def run_import(self, content, kind='purchase', filename='RCV_COMPRA_REGISTRO_76086428-5_202611.csv',
                   state='registered'):
        wizard = self.env['om.l10n.cl.rcv.import'].create({
            'company_id': self.company.id, 'kind': kind, 'period': date(2026, 11, 1), 'sii_state': state,
            'data_file': BinaryBytes(content.encode('utf-8'), filename), 'filename': filename})
        wizard.action_import()
        return self.env['om.l10n.cl.rcv.line'].search([('company_id', '=', self.company.id), ('kind', '=', kind),
                                                       ('period', '=', date(2026, 11, 1))])

    def line(self, lines, folio):
        return lines.filtered(lambda line: normalize_folio(line.folio) == folio)

    def test_purchase_register(self):
        """Matched on (issuer RUT, document type, folio): equal amounts are matched, other amounts flagged but
        still linked; a document only in the SII and a bill only in the books are listed; the reception date goes
        to the bill and the purchase type is read; importing again does not double."""
        first = self.bill('1001', 100000.0)
        second = self.bill('1002', 150000.0)
        books_only = self.bill('1003', 10000.0, '2026-11-20')
        lines = self.run_import(PURCHASES)
        matched, difference, sii_only = self.line(lines, '1001'), self.line(lines, '1002'), self.line(lines, '77')
        self.assertEqual((matched.match_state, matched.move_id), ('matched', first))
        self.assertEqual((difference.match_state, difference.move_id), ('difference', second))
        self.assertEqual(difference.difference, 238000.0 - 178500.0)
        self.assertEqual(sii_only.match_state, 'sii_only')
        self.assertEqual(sii_only.purchase_type, 'common_use')
        self.assertEqual(matched.purchase_type, 'business')
        self.assertEqual(self.line(lines, '1003').match_state, 'books_only')
        self.assertEqual(self.line(lines, '1003').move_id, books_only)
        self.assertEqual(first.om_cl_sii_reception_date, date(2026, 11, 6))
        self.assertEqual(matched.partner_id, self.vendor)
        self.assertEqual(first._om_cl_rcv_purchase_type(), 'business')
        again = self.run_import(PURCHASES)
        self.assertEqual(len(again), 4)

    def test_pending_deadline(self):
        """A pending purchase has 8 days from its reception by the SII to be accepted or claimed."""
        lines = self.run_import(PENDING, filename='RCV_COMPRA_PENDIENTE_76086428-5_202611.csv', state='pending')
        pending = self.line(lines, '55')
        self.assertEqual(pending.sii_state, 'pending')
        self.assertEqual(pending.deadline, date(2026, 11, 25) + timedelta(days=8))
        self.assertEqual(pending.with_context(tz='UTC').deadline_status,
                         'passed' if fields.Date.today() > pending.deadline else
                         ('soon' if (pending.deadline - fields.Date.today()).days <= 2 else 'open'))

    def test_sales_register_and_boleta_summary(self):
        """A sale is keyed on the RUT of the company; the boleta line is a summary compared with the boletas of the
        month."""
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.customer.id, 'invoice_date': date(2026, 11, 3),
            'journal_id': self.company_data['default_journal_sale'].id,
            'l10n_latam_document_type_id': self.invoice_type.id,
            'invoice_line_ids': [Command.create({
                'name': 'Vino', 'quantity': 1, 'price_unit': 300000.0,
                'tax_ids': [Command.set(self.chart.ref('ITAX_19').ids)]})],
        })
        invoice.action_post()
        lines = self.run_import(SALES.replace(';501;', ';%s;' % invoice.l10n_latam_document_number),
                                kind='sale', filename='RCV_VENTA_76086428-5_202611.csv')
        sale = lines.filtered(lambda line: line.document_type_code == '33')
        self.assertEqual((sale.match_state, sale.move_id), ('matched', invoice))
        summary = lines.filtered('is_summary')
        self.assertEqual((summary.document_type_code, summary.document_count, summary.match_state),
                         ('39', 12, 'sii_only'))

    def test_wrong_file(self):
        with self.assertRaises(UserError):
            self.run_import("Nombre;Valor\nA;1\n")
