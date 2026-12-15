from datetime import date, datetime

from odoo import Command
from odoo.tests import tagged
from odoo.tools import BinaryBytes

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

REPORT = 'om.l10n.hu.nav.check'
OPTIONS = {'date_preset': 'custom', 'date_from': '2026-04-01', 'date_to': '2026-04-30'}
XML = '''<InvoiceData xmlns="http://schemas.nav.gov.hu/OSA/3.0/data"><invoiceMain><invoice><invoiceSummary>
<summaryGrossData><invoiceGrossAmount>%(gross)s</invoiceGrossAmount>
<invoiceGrossAmountHUF>%(gross)s</invoiceGrossAmountHUF>
</summaryGrossData></invoiceSummary></invoice></invoiceMain></InvoiceData>'''


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuNavCheck(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.tax = cls.env['account.chart.template'].ref('F27')

    def invoice(self, price, state=False, sent=None, move_type='out_invoice', day=date(2026, 4, 10), **values):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': self.partner_a.id, 'invoice_date': day, 'date': day,
            'invoice_line_ids': [Command.create({
                'name': 'Goods', 'price_unit': price, 'tax_ids': [Command.set(self.tax.ids)]})]})
        move.action_post()
        move.write({
            'l10n_hu_edi_state': state, 'l10n_hu_edi_send_time': datetime(2026, 4, 11) if state else False,
            'l10n_hu_edi_attachment': BinaryBytes((XML % {'gross': sent}).encode()) if sent is not None else False,
            **values})
        return move

    def lines(self, **extra):
        """{status: {invoice: values}}"""
        data = self.env[REPORT]._om_compute(self.env[REPORT]._om_normalize_options({**OPTIONS, **extra}))
        return {node['line']['id'].removeprefix('group-'): {
            child['name']: child['line']['values'] for child in node['children']} for node in data['tree']}

    def test_invoices_by_status(self):
        not_sent = self.invoice(1000.0)
        rejected = self.invoice(2000.0, 'rejected', 9999, l10n_hu_edi_messages={
            'error_title': 'The invoice was rejected by the NAV.', 'errors': ['Wrong tax number']})
        warning = self.invoice(3000.0, 'confirmed_warning', 3810)
        confirmed = self.invoice(4000.0, 'confirmed', 5080)
        refund = self.invoice(100.0, 'confirmed', -127, 'out_refund')
        self.invoice(700.0, day=date(2026, 5, 2))
        cancelled = self.invoice(500.0, 'cancelled', 635)
        cancelled.state = 'cancel'
        self.invoice(600.0).state = 'cancel'
        lines = self.lines(to_do=False)
        self.assertEqual({key: set(value) for key, value in lines.items()}, {
            'not_sent': {not_sent.name}, 'rejected': {rejected.name}, 'warning': {warning.name},
            'cancelled': {cancelled.name}, 'confirmed': {confirmed.name, refund.name}})
        row = lines['rejected'][rejected.name]
        self.assertEqual(row['message'], 'The invoice was rejected by the NAV. - Wrong tax number')
        self.assertEqual((row['gross'], row['difference']), (2540, 0))
        self.assertEqual(lines['confirmed'][refund.name]['difference'], 0)
        self.assertNotIn('confirmed', self.lines(to_do=True))

    def test_difference_with_the_xml_sent(self):
        move = self.invoice(4000.0, 'confirmed', 5000)
        lines = self.lines(to_do=True)
        self.assertEqual(lines['confirmed'][move.name]['difference'], 80)

    def test_amount_of_the_localization_xml(self):
        """The XML file of the localization gives the gross amount the report reads."""
        if not self.company_data['company'].vat:
            self.company_data['company'].vat = '12345676-2-41'
        move = self.invoice(1234.0)
        move.write({'l10n_hu_edi_attachment': BinaryBytes(move._l10n_hu_edi_generate_xml()),
                    'l10n_hu_edi_state': 'sent'})
        row = self.lines()['waiting'][move.name]
        self.assertEqual((row['gross'], row['gross_sent'], row['difference']), (1567.18, 1567.18, 0))

    def test_report_and_drill(self):
        self.invoice(1000.0)
        report = self.env[REPORT].om_get_report(OPTIONS)
        self.assertEqual(report['lines'][0]['id'], 'group-not_sent')
        action = self.env[REPORT]._om_line_action(
            self.env[REPORT]._om_normalize_options(OPTIONS), 'group-not_sent')
        self.assertEqual(self.env['account.move'].search_count(action['domain']), 1)
