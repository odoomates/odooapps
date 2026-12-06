import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

CONNECTION = 'odoo.addons.om_l10n_uk_mtd.models.connection'
CLIENT = {'user_agent': 'Mozilla/5.0 (X11; Linux x86_64)', 'device_id': 'beec798b-b366-47fa-b1f8-92cede14a1ce',
          'screens': [{'width': 1920, 'height': 1080, 'scaling_factor': 1.25, 'colour_depth': 24}],
          'window_width': 1256, 'window_height': 803, 'timezone': 'UTC+01:00'}
SERVER = {'public_ip': '81.2.69.142', 'public_port': '51234'}


class FakeResponse:

    def __init__(self, status_code, payload):
        self.status_code = status_code
        self.payload = payload
        self.content = json.dumps(payload).encode() if payload is not None else b''
        self.text = self.content.decode()

    def json(self):
        if self.payload is None:
            raise ValueError('no content')
        return self.payload


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestUkMtd(AccountTestInvoicingCommon):
    """Every HMRC call is mocked: nothing leaves the test."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country('gb')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.write({'vat': 'GB123456782', 'om_tax_return_period': 'quarterly', 'om_tax_return_first_month': '1'})
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cls.partner_a.id, 'invoice_date': '2026-02-10',
            'date': '2026-02-10', 'company_id': cls.company.id,
            'invoice_line_ids': [Command.create({
                'name': 'line', 'quantity': 1, 'price_unit': 1000.55, 'account_id': chart.ref('400000').id,
                'tax_ids': [Command.set(chart.ref('ST11').ids)]})],
        }).action_post()
        cls.connection = cls.env['om.l10n.uk.mtd.connection'].create({
            'company_id': cls.company.id, 'client_id': 'test-client-id', 'client_secret': 'test-client-secret',
            'vendor_public_ip': '85.9.12.3'})
        cls.vat_return = cls.env['om.l10n.uk.vat.return'].create({
            'company_id': cls.company.id, 'period_type': 'quarterly', 'date_from': '2026-01-01', 'period_key': '26A1'})
        cls.vat_return.action_compute()

    def connect(self):
        self.connection._mtd_store_tokens({'access_token': 'access-1', 'refresh_token': 'refresh-1',
                                           'expires_in': 14400})

    def test_secret_and_tokens_encrypted(self):
        self.connect()
        self.assertTrue(self.connection.client_secret_set)
        self.assertFalse(self.connection.client_secret)
        self.env.flush_all()
        self.env.cr.execute("SELECT client_secret_enc, access_token_enc, refresh_token_enc "
                            "FROM om_l10n_uk_mtd_connection WHERE id = %s", [self.connection.id])
        stored = self.env.cr.fetchone()
        self.assertTrue(all(stored))
        self.assertNotIn('test-client-secret', stored[0])
        self.assertNotIn('access-1', stored[1])
        self.assertNotIn('refresh-1', stored[2])
        self.assertEqual(self.connection._mtd_secret(), 'test-client-secret')
        self.assertEqual(self.connection.state, 'connected')

    def test_oauth_flow(self):
        url = urlparse(self.connection._mtd_authorize_url())
        self.assertEqual(url.netloc, 'test-www.tax.service.gov.uk')
        query = parse_qs(url.query)
        self.assertEqual(query['client_id'], ['test-client-id'])
        self.assertEqual(query['scope'], ['read:vat write:vat'])
        self.assertTrue(query['redirect_uri'][0].endswith('/om_l10n_uk_mtd/oauth/callback'))
        state = query['state'][0]
        with patch(CONNECTION + '.requests.post') as post:
            with self.assertRaises(UserError):
                self.connection._mtd_oauth_callback('forged-state', 'code-1')
            post.assert_not_called()
            post.return_value = FakeResponse(200, {'access_token': 'access-1', 'refresh_token': 'refresh-1',
                                                   'expires_in': 14400})
            self.connection._mtd_oauth_callback(state, 'code-1')
        data = post.call_args.kwargs['data']
        self.assertEqual(post.call_args.args[0], 'https://test-api.service.hmrc.gov.uk/oauth/token')
        self.assertEqual((data['grant_type'], data['code'], data['client_secret']),
                         ('authorization_code', 'code-1', 'test-client-secret'))
        self.assertEqual(self.connection.state, 'connected')
        self.assertEqual(self.connection._mtd_access_token(), 'access-1')

    def test_expired_token_refreshed(self):
        self.connect()
        self.connection.token_expiry = fields.Datetime.now() - timedelta(minutes=1)
        with patch(CONNECTION + '.requests.post',
                   return_value=FakeResponse(200, {'access_token': 'access-2', 'refresh_token': 'refresh-2',
                                                   'expires_in': 14400})) as post:
            self.assertEqual(self.connection._mtd_access_token(), 'access-2')
        self.assertEqual(post.call_args.kwargs['data']['grant_type'], 'refresh_token')
        self.assertEqual(post.call_args.kwargs['data']['refresh_token'], 'refresh-1')

    def test_fraud_prevention_headers(self):
        headers = self.connection._mtd_fraud_headers(CLIENT, SERVER)
        self.assertEqual(len(headers), 16)
        self.assertEqual(headers['Gov-Client-Connection-Method'], 'WEB_APP_VIA_SERVER')
        self.assertEqual(headers['Gov-Client-Public-IP'], '81.2.69.142')
        self.assertEqual(headers['Gov-Client-Public-Port'], '51234')
        self.assertEqual(headers['Gov-Client-Device-ID'], CLIENT['device_id'])
        self.assertEqual(headers['Gov-Client-Screens'], 'width=1920&height=1080&scaling-factor=1.25&colour-depth=24')
        self.assertEqual(headers['Gov-Client-Window-Size'], 'width=1256&height=803')
        self.assertEqual(headers['Gov-Client-Timezone'], 'UTC+01:00')
        self.assertEqual(headers['Gov-Vendor-Public-IP'], '85.9.12.3')
        self.assertEqual(headers['Gov-Vendor-Forwarded'], 'by=85.9.12.3&for=81.2.69.142')
        self.assertEqual(headers['Gov-Vendor-Product-Name'], 'Odoo%20Mates%20MTD%20VAT')
        self.assertTrue(headers['Gov-Client-Public-IP-Timestamp'].endswith('Z'))
        # a private address is not a public IP: not sent
        private = self.connection._mtd_fraud_headers(CLIENT, {'public_ip': '10.0.0.4', 'public_port': '5000'})
        self.assertEqual((private['Gov-Client-Public-IP'], private['Gov-Client-Public-Port']), ('', ''))
        self.assertEqual(private['Gov-Vendor-Forwarded'], '')

    def test_submit_return(self):
        # a repayment: box 5 is negative on the return, sent positive
        repayment = {'1': 100.0, '2': 0.0, '3': 100.0, '4': 350.25, '5': -250.25, '6': 500.0, '7': 1750.0,
                     '8': 0.0, '9': 0.0}
        with patch.object(type(self.vat_return), '_uk_boxes', return_value=repayment):
            self.assertEqual(self.vat_return._mtd_body()['netVatDue'], 250.25)
        self.connect()
        self.vat_return.mtd_declaration_date = fields.Datetime.now()
        receipt = {'processingDate': '2026-04-20T10:15:30.000Z', 'formBundleNumber': '256660290587',
                   'paymentIndicator': 'BANK', 'chargeRefNumber': 'aCxFaNx0FZsCvyWF'}
        with patch(CONNECTION + '.requests.request', return_value=FakeResponse(201, receipt)) as request:
            self.vat_return._mtd_submit(self.connection, CLIENT, SERVER)
        method, url = request.call_args.args
        self.assertEqual((method, url), ('POST', 'https://test-api.service.hmrc.gov.uk/organisations/vat/123456782/returns'))
        headers = request.call_args.kwargs['headers']
        self.assertEqual(headers['Authorization'], 'Bearer access-1')
        self.assertEqual(headers['Accept'], 'application/vnd.hmrc.1.0+json')
        self.assertEqual(headers['Gov-Client-Connection-Method'], 'WEB_APP_VIA_SERVER')
        body = request.call_args.kwargs['json']
        self.assertEqual(body, {
            'periodKey': '26A1', 'vatDueSales': 200.11, 'vatDueAcquisitions': 0.0, 'totalVatDue': 200.11,
            'vatReclaimedCurrPeriod': 0.0, 'netVatDue': 200.11, 'totalValueSalesExVAT': 1000,
            'totalValuePurchasesExVAT': 0, 'totalValueGoodsSuppliedExVAT': 0, 'totalAcquisitionsExVAT': 0,
            'finalised': True})
        self.assertIsInstance(body['totalValueSalesExVAT'], int)
        self.assertEqual(self.vat_return.state, 'filed')
        self.assertTrue(self.vat_return.mtd_submitted)
        self.assertEqual(self.vat_return.reference, '256660290587')
        self.assertEqual(self.vat_return.mtd_charge_ref, 'aCxFaNx0FZsCvyWF')
        self.assertEqual(self.vat_return.mtd_processing_date, fields.Datetime.to_datetime('2026-04-20 10:15:30'))
        self.assertTrue(self.vat_return.filed_on)

    def test_submit_refused_by_hmrc_keeps_the_return(self):
        """HMRC refuses: the return stays in draft (the operation runs in a savepoint, as the controller
        does)."""
        self.connect()
        self.vat_return.mtd_declaration_date = fields.Datetime.now()
        error = {'code': 'INVALID_REQUEST', 'message': 'Invalid request',
                 'errors': [{'code': 'DUPLICATE_SUBMISSION', 'message': 'The VAT return was already submitted'}]}
        with patch(CONNECTION + '.requests.request', return_value=FakeResponse(403, error)):
            with self.assertRaisesRegex(UserError, 'DUPLICATE_SUBMISSION'), self.env.cr.savepoint():
                self.vat_return._mtd_submit(self.connection, CLIENT, SERVER)
        self.vat_return.invalidate_recordset()
        self.assertEqual(self.vat_return.state, 'draft')
        self.assertFalse(self.vat_return.reference)

    def test_submit_needs_declaration_and_period_key(self):
        self.connect()
        with patch(CONNECTION + '.requests.request') as request:
            with self.assertRaises(UserError):
                self.vat_return._mtd_submit(self.connection, CLIENT, SERVER)
            self.vat_return.write({'mtd_declaration_date': fields.Datetime.now(), 'period_key': False})
            with self.assertRaises(UserError):
                self.vat_return._mtd_submit(self.connection, CLIENT, SERVER)
            request.assert_not_called()
        wizard = self.env['om.l10n.uk.mtd.submit.wizard'].create({'return_id': self.vat_return.id})
        with self.assertRaises(UserError):
            wizard.action_submit()

    def test_obligations(self):
        self.connect()
        payload = {'obligations': [
            {'periodKey': '26A1', 'start': '2026-01-01', 'end': '2026-03-31', 'due': '2026-05-07', 'status': 'O'},
            {'periodKey': '25A4', 'start': '2025-10-01', 'end': '2025-12-31', 'due': '2026-02-07', 'status': 'F',
             'received': '2026-02-01'},
        ]}
        Obligation = self.env['om.l10n.uk.mtd.obligation']
        with patch(CONNECTION + '.requests.request', return_value=FakeResponse(200, payload)) as request:
            Obligation._mtd_sync(self.connection, CLIENT, SERVER)
            Obligation._mtd_sync(self.connection, CLIENT, SERVER)
        self.assertTrue(request.call_args.args[1].endswith('/organisations/vat/123456782/obligations'))
        obligations = Obligation.search([('company_id', '=', self.company.id)])
        self.assertEqual(len(obligations), 2)
        open_one = obligations.filtered(lambda obligation: obligation.period_key == '26A1')
        self.assertEqual(open_one.vat_return_id, self.vat_return)
        older = obligations - open_one
        action = older.action_create_return()
        created = self.env['om.l10n.uk.vat.return'].browse(action['res_id'])
        self.assertEqual((created.period_key, created.date_from, created.date_to),
                         ('25A4', fields.Date.to_date('2025-10-01'), fields.Date.to_date('2025-12-31')))

    def test_liabilities_and_payments(self):
        self.connect()
        answers = [
            FakeResponse(200, {'liabilities': [{'taxPeriod': {'from': '2026-01-01', 'to': '2026-03-31'},
                                                'type': 'VAT Return Debit Charge', 'originalAmount': 200.11,
                                                'outstandingAmount': 50.0, 'due': '2026-05-07'}]}),
            FakeResponse(200, {'payments': [{'amount': 150.11, 'received': '2026-05-01'}]}),
        ]
        with patch(CONNECTION + '.requests.request', side_effect=answers):
            rows = self.env['om.l10n.uk.mtd.liability']._mtd_sync(self.connection, CLIENT, SERVER)
        self.assertEqual(sorted(rows.mapped('kind')), ['liability', 'payment'])
        self.assertEqual(rows.filtered(lambda row: row.kind == 'liability').outstanding_amount, 50.0)

    def test_revoked_token_refreshed_once(self):
        self.connect()
        answers = [FakeResponse(401, {'code': 'INVALID_CREDENTIALS', 'message': 'Invalid Authentication'}),
                   FakeResponse(200, {'obligations': []})]
        token = FakeResponse(200, {'access_token': 'access-2', 'refresh_token': 'refresh-2', 'expires_in': 14400})
        with patch(CONNECTION + '.requests.request', side_effect=answers) as request, \
                patch(CONNECTION + '.requests.post', return_value=token):
            self.env['om.l10n.uk.mtd.obligation']._mtd_sync(self.connection, CLIENT, SERVER)
        self.assertEqual(request.call_args.kwargs['headers']['Authorization'], 'Bearer access-2')

    def test_only_administrators(self):
        user = self.env['res.users'].create({
            'name': 'Bookkeeper', 'login': 'uk_mtd_bookkeeper', 'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set(self.env.ref('account.group_account_user').ids)]})
        with self.assertRaises(AccessError):
            self.connection.with_user(user)._mtd_authorize_url()
        with self.assertRaises(AccessError):
            self.vat_return.with_user(user).action_mtd_submit()
