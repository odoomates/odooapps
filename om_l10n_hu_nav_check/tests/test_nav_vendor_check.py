from datetime import date
from unittest.mock import patch

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.l10n_hu_edi.models.l10n_hu_edi_connection import L10nHuEdiConnection, L10nHuEdiConnectionError

REPORT = 'om.l10n.hu.nav.vendor.check'
OPTIONS = {'date_preset': 'custom', 'date_from': '2026-04-01', 'date_to': '2026-04-30', 'to_do': False}
ANSWER = '''<QueryInvoiceDigestResponse xmlns="http://schemas.nav.gov.hu/OSA/3.0/api"
 xmlns:common="http://schemas.nav.gov.hu/NTCA/1.0/common"><common:result><common:funcCode>OK</common:funcCode>
</common:result><invoiceDigestResult><currentPage>%s</currentPage><availablePage>%s</availablePage>%s
</invoiceDigestResult></QueryInvoiceDigestResponse>'''


def digest(number, net=1000, vat=270, day='2026-04-10', **values):
    values = {
        'invoiceNumber': number, 'invoiceOperation': 'CREATE', 'invoiceIssueDate': day,
        'supplierTaxNumber': '27470217', 'supplierName': 'Goodo Systems Kft.', 'currency': 'HUF',
        'invoiceNetAmount': net, 'invoiceNetAmountHUF': net, 'invoiceVatAmount': vat, 'invoiceVatAmountHUF': vat,
        'transactionId': 'T-%s' % number, 'index': 1, 'insDate': '2026-04-10T16:59:29Z', **values}
    return '<invoiceDigest>%s</invoiceDigest>' % ''.join(
        f'<{key}>{value}</{key}>' for key, value in values.items() if value is not None)


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestHuNavVendorCheck(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template('hu')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({
            'vat': '27725414-2-13', 'l10n_hu_edi_server_mode': 'test', 'l10n_hu_edi_username': 'this',
            'l10n_hu_edi_password': 'that', 'l10n_hu_edi_signature_key': 'some_key',
            'l10n_hu_edi_replacement_key': 'abcdefghijklmnop'})
        cls.tax = cls.env['account.chart.template'].ref('V27')
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Goodo Systems Kft.', 'country_id': cls.env.ref('base.hu').id, 'vat': '27470217-2-41'})

    def bill(self, ref, price=1000.0, day=date(2026, 4, 10), post=True, move_type='in_invoice', **values):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': self.vendor.id, 'invoice_date': day, 'date': day, 'ref': ref,
            'invoice_line_ids': [Command.create({
                'name': 'Goods', 'price_unit': price, 'tax_ids': [Command.set(self.tax.ids)]})], **values})
        if post:
            move.action_post()
        return move

    def ask(self, *pages, date_from=date(2026, 4, 1), date_to=date(2026, 4, 30)):
        """Ask NAV, which answers with ``pages``; the questions it got."""
        questions = []

        def answer(connection, mode, service, data, timeout=20):
            self.assertEqual((mode, service), ('test', 'queryInvoiceDigest'))
            questions.append(etree.fromstring(data))
            page = int(questions[-1].findtext('{*}page'))
            return etree.fromstring(ANSWER % (page, len(pages), pages[page - 1] if pages else ''))

        with patch.object(L10nHuEdiConnection, '_call_nav_endpoint', answer):
            self.env['om.l10n.hu.nav.ask'].create({
                'company_id': self.company.id, 'date_from': date_from, 'date_to': date_to}).action_ask()
        return questions

    def lines(self, **extra):
        """{group: {invoice number: values}}"""
        report = self.env[REPORT]
        data = report._om_compute(report._om_normalize_options({**OPTIONS, **extra}))
        return {node['line']['id'].removeprefix('group-'): {
            child['name']: child['line']['values'] for child in node['children']} for node in data['tree']}

    def test_groups(self):
        self.bill('A-1')
        self.bill('a-2 ', 900.0)
        self.bill('A-3', post=False)
        self.bill('TYPO', 5000.0)
        self.bill('A-6')
        self.bill('A-6', 800.0)
        self.bill('ONLY-HERE', 300.0)
        self.bill('A-7', day=date(2026, 5, 4))
        self.bill('C-1', 100.0, move_type='in_refund')
        self.ask(
            digest('A-1') + digest('A-2') + digest('A-3') + digest('A-4', 400, 108),
            digest('A-5', 5000, 1350) + digest('A-6') + digest('A-7')
            + digest('C-1', -100, -27, invoiceOperation='STORNO', originalInvoiceNumber='A-1'))
        lines = self.lines()
        self.assertEqual({group: set(found) for group, found in lines.items()}, {
            'missing': {'A-4'}, 'difference': {'A-2'}, 'reference': {'A-5'}, 'duplicate': {'A-6'},
            'not_at_nav': {'ONLY-HERE'}, 'draft': {'A-3'}, 'matched': {'A-1', 'A-6', 'A-7', 'C-1'}})
        self.assertEqual(lines['missing']['A-4']['nav'], 508)
        row = lines['difference']['A-2']
        self.assertEqual((row['nav'], row['books'], row['difference']), (1270, 1143, -127))
        self.assertIn('TYPO', lines['reference']['A-5']['note'])
        self.assertEqual((lines['matched']['C-1']['nav'], lines['matched']['C-1']['books']), (-127, -127))
        self.assertNotIn('matched', self.lines(to_do=True))

    def test_question(self):
        """By invoice date, 35 days at most each, every page; asked again, nothing is doubled."""
        questions = self.ask(digest('A-1'), date_from=date(2026, 3, 1), date_to=date(2026, 4, 30))
        self.assertEqual([(q.findtext('.//{*}dateFrom'), q.findtext('.//{*}dateTo')) for q in questions],
                         [('2026-03-01', '2026-04-04'), ('2026-04-05', '2026-04-30')])
        self.assertEqual({q.findtext('{*}invoiceDirection') for q in questions}, {'INBOUND'})
        self.assertEqual(len(self.ask(digest('A-1', 2000, 540), digest('A-2'))), 2)
        invoices = self.env['om.l10n.hu.nav.invoice'].search([('company_id', '=', self.company.id)], order='name')
        self.assertEqual(invoices.mapped('name'), ['A-1', 'A-2'])
        self.assertEqual(invoices[0].amount_total_huf, 2540)

    def test_not_at_nav_needs_the_whole_period(self):
        """Without NAV asked for every day, no bill is said to be missing there."""
        self.bill('ONLY-HERE')
        report = self.env[REPORT]
        self.assertFalse(self.lines())
        self.ask(date_to=date(2026, 4, 15))
        self.assertFalse(self.lines())
        self.assertTrue(report._om_notice(report._om_normalize_options(OPTIONS)))
        self.ask(date_from=date(2026, 4, 16))
        self.assertEqual(set(self.lines()), {'not_at_nav'})
        self.assertFalse(report._om_notice(report._om_normalize_options(OPTIONS)))

    def test_invoice_of_another_period(self):
        """A bill of April NAV dates in May is at NAV."""
        self.bill('L-1', day=date(2026, 4, 30))
        self.bill('L-2', day=date(2026, 4, 30))
        self.ask(digest('L-1', day='2026-05-02'), date_to=date(2026, 5, 31))
        # the invoice of May is stored, the report is of April
        self.assertEqual({group: set(found) for group, found in self.lines().items()}, {'not_at_nav': {'L-2'}})

    def test_vendor_numbers_and_batches(self):
        """The same number from another vendor is another invoice; a group member, a batch and an EU number match."""
        self.vendor.vat = 'HU27470217'
        self.bill('A-1')
        self.bill('B-9-2', 100.0, move_type='in_refund')
        self.ask(
            digest('A-1', supplierTaxNumber='11111111', transactionId='X')
            + digest('A-1', supplierTaxNumber='17780120', supplierGroupMemberTaxNumber='27470217')
            + digest('B-9', -100, -27, batchIndex=2, invoiceOperation='STORNO'))
        lines = self.lines()
        self.assertEqual({group: set(found) for group, found in lines.items()},
                         {'missing': {'A-1'}, 'matched': {'A-1', 'B-9'}})
        self.assertEqual(lines['missing']['A-1']['vat'], '11111111')

    def test_foreign_currency_and_no_amount(self):
        """Compared in the currency of the invoice; an invoice NAV gives no amount of is not called different."""
        euro = self.env.ref('base.EUR')
        euro.active = True
        self.bill('E-1', 100.0, currency_id=euro.id)
        self.bill('S-1', 777.0)
        self.ask(digest('E-1', 100, 27, currency='EUR', invoiceNetAmountHUF=39000, invoiceVatAmountHUF=10530)
                 + digest('S-1', 1000, None, invoiceVatAmountHUF=None))
        lines = self.lines()
        self.assertEqual({group: set(found) for group, found in lines.items()}, {'matched': {'E-1', 'S-1'}})
        self.assertEqual(lines['matched']['S-1']['difference'], 0)

    def test_errors_and_rights(self):
        self.ask(digest('A-1'))
        with patch.object(L10nHuEdiConnection, '_call_nav_endpoint', side_effect=L10nHuEdiConnectionError('down')), \
                self.assertRaisesRegex(UserError, 'down'):
            self.env['om.l10n.hu.nav.ask'].create({'company_id': self.company.id}).action_ask()
        self.assertEqual(self.env['om.l10n.hu.nav.query'].search_count([('company_id', '=', self.company.id)]), 1)
        self.company.l10n_hu_edi_server_mode = 'demo'
        with self.assertRaisesRegex(UserError, 'credentials'):
            self.env['om.l10n.hu.nav.ask'].create({'company_id': self.company.id}).action_ask()
        accountant = new_test_user(self.env, 'hu_accountant', groups='account.group_account_user',
                                   company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        invoice = self.env['om.l10n.hu.nav.invoice'].with_user(accountant).search([])
        self.assertEqual(invoice.name, 'A-1')
        with self.assertRaises(AccessError):
            invoice.name = 'B'

    def test_report_and_drill(self):
        bill = self.bill('A-1', 900.0)
        self.ask(digest('A-1') + digest('A-2'))
        self.assertEqual([line['id'] for line in self.env[REPORT].om_get_report(OPTIONS)['lines'][:2]],
                         ['group-missing', 'group-difference'])
        options = self.env[REPORT]._om_normalize_options(OPTIONS)
        action = self.env[REPORT]._om_line_action(options, 'group-difference')
        self.assertEqual(self.env['account.move'].search(action['domain']), bill)
        action = self.env[REPORT]._om_line_action(options, 'group-missing')
        self.assertEqual(self.env[action['res_model']].search(action['domain']).name, 'A-2')
