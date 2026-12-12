from datetime import date

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestF29(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cl')
    @AccountTestInvoicingCommon.setup_chart_template('cl')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.write({'vat': '76086428-5', 'om_cl_ppm_rate': 1.5})
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        ref = cls.chart.ref
        cls.sale_vat, cls.purchase_vat = ref('ITAX_19'), ref('OTAX_19')
        cls.common_vat, cls.lost_vat = ref('iva_compra_uso_comun'), ref('iva_compra_no_recup')
        cls.sale_journal = cls.env['account.journal'].create({
            'name': 'Sales', 'code': 'VTA', 'type': 'sale', 'company_id': cls.company.id,
            'l10n_latam_use_documents': False})
        cls.purchase_journal = cls.env['account.journal'].create({
            'name': 'Purchases', 'code': 'CMP', 'type': 'purchase', 'company_id': cls.company.id,
            'l10n_latam_use_documents': False})
        country = cls.env.ref('base.cl').id
        cls.customer = cls.env['res.partner'].create({
            'name': 'Viña Sur SpA', 'vat': '77777777-7', 'country_id': country, 'l10n_cl_sii_taxpayer_type': '1'})
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Ferretería Norte Ltda', 'vat': '96790240-3', 'country_id': country,
            'l10n_cl_sii_taxpayer_type': '1'})

    def document(self, move_type, day, amount, taxes):
        sale = move_type.startswith('out')
        move = self.env['account.move'].create({
            'move_type': move_type, 'journal_id': (self.sale_journal if sale else self.purchase_journal).id,
            'partner_id': (self.customer if sale else self.vendor).id, 'invoice_date': fields.Date.to_date(day),
            'invoice_line_ids': [Command.create({
                'name': 'Line', 'quantity': 1, 'price_unit': amount,
                'account_id': self.chart.ref('account_310115' if sale else 'account_410230').id,
                'tax_ids': [Command.set(taxes.ids)]})],
        })
        move.action_post()
        return move

    def f29(self, date_from):
        f29 = self.env['om.l10n.cl.f29'].create({'company_id': self.company.id,
                                                 'date_from': fields.Date.to_date(date_from)})
        f29.action_compute()
        return f29

    def codes(self, f29):
        return {line.key: line.amount for line in f29.code_ids}

    def counts(self, f29):
        return {line.key: line.count for line in f29.code_ids}

    def test_codes_and_credit_carried_forward(self):
        """November: VAT debit 502, credit 520, the credit (77) carried forward; December: the credit comes back in
        504 updated by the UTM, the VAT to pay (89), the PPM (563 x 115 = 62) and the total (91); due the 20th."""
        self.env['om.l10n.cl.utm'].create([{'month': '2026-11-01', 'value': 66000.0},
                                           {'month': '2026-12-15', 'value': 66660.0}])
        self.document('out_invoice', '2026-11-05', 1000000.0, self.sale_vat)
        self.document('in_invoice', '2026-11-10', 2000000.0, self.purchase_vat)
        november = self.f29('2026-11-01')
        codes = self.codes(november)
        self.assertEqual((codes['502'], codes['520'], codes['538'], codes['537']),
                         (190000.0, 380000.0, 190000.0, 380000.0))
        self.assertEqual((codes['77'], codes['89']), (190000.0, 0.0))
        self.assertEqual((self.counts(november)['502'], self.counts(november)['520']), (1, 1))
        self.assertEqual(november.date_due, date(2026, 12, 20))
        self.document('out_invoice', '2026-12-03', 3000000.0, self.sale_vat)
        december = self.f29('2026-12-01')
        codes = self.codes(december)
        self.assertEqual(codes['504'], 191900.0)
        self.assertEqual((codes['537'], codes['89'], codes['77']), (191900.0, 378100.0, 0.0))
        ppm = december.code_ids.filtered(lambda line: line.key == '62')
        self.assertEqual((ppm.base, ppm.rate, ppm.amount), (3000000.0, 1.5, 45000.0))
        self.assertEqual(codes['91'], 378100.0 + 45000.0 + codes['151'])
        self.assertEqual((december.vat_payable, december.credit_forward), (378100.0, 0.0))
        with self.assertRaises(ValidationError):
            self.env['om.l10n.cl.f29'].create({'company_id': self.company.id, 'date_from': '2026-12-01',
                                               'period_type': 'quarterly'})

    def test_common_use_and_non_recoverable_vat(self):
        """The common-use VAT is credited in the proportion of taxed sales of the year (600,000 of 1,000,000 =
        60 %), the rest is lost; the non-recoverable VAT gives no credit (564/521)."""
        self.document('out_invoice', '2026-01-10', 600000.0, self.sale_vat)
        self.document('out_invoice', '2026-02-10', 400000.0, self.env['account.tax'])
        self.document('in_invoice', '2026-03-05', 1000000.0, self.common_vat)
        self.document('in_invoice', '2026-03-06', 500000.0, self.lost_vat)
        march = self.f29('2026-03-01')
        codes = self.codes(march)
        self.assertEqual(march.common_use_ratio, 60.0)
        self.assertEqual((codes['common_use'], codes['common_credited'], codes['common_lost']),
                         (190000.0, 114000.0, 76000.0))
        self.assertEqual((codes['520'], codes['521'], codes['not_recoverable']), (114000.0, 500000.0, 95000.0))
        self.assertEqual(self.counts(march)['521'], 1)
        self.assertEqual(codes['537'], 114000.0)
        february = self.f29('2026-02-01')
        self.assertEqual(self.codes(february)['142'], 400000.0)

    def test_notes_of_an_earlier_period_and_manual_codes(self):
        """A credit note of December on a November invoice reduces the debits of December (510) and shows on its
        own line and as a check; a code changed by hand stays when computed again and the totals follow."""
        invoice = self.document('out_invoice', '2026-11-05', 1000000.0, self.sale_vat)
        self.document('out_invoice', '2026-12-05', 2000000.0, self.sale_vat)
        credit_note = invoice._reverse_moves([{'date': fields.Date.to_date('2026-12-10'),
                                               'invoice_date': fields.Date.to_date('2026-12-10')}])
        credit_note.action_post()
        december = self.f29('2026-12-01')
        codes = self.codes(december)
        self.assertEqual((codes['502'], codes['510'], codes['538']), (380000.0, 190000.0, 190000.0))
        self.assertEqual(codes['earlier_notes'], -190000.0)
        self.assertIn('earlier_note', december.check_ids.mapped('code'))
        line = december.code_ids.filtered(lambda line: line.key == '520')
        line.amount = 50000.0
        self.assertTrue(line.is_manual)
        self.assertEqual(self.codes(december)['89'], 140000.0)
        december.action_compute()
        self.assertEqual(self.codes(december)['520'], 50000.0)
        self.assertEqual(self.codes(december)['89'], 140000.0)
        line.action_reset_to_computed()
        self.assertEqual(self.codes(december)['89'], 190000.0)
