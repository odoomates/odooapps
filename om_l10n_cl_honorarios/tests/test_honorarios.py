from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.om_l10n_cl_honorarios.models.account_move import KEEP


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestHonorarios(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('cl')
    @AccountTestInvoicingCommon.setup_chart_template('cl')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.chart = cls.env['account.chart.template'].with_company(cls.company)
        cls.tax_2026 = cls.chart.ref('I_IR2C_2026')
        cls.tax_2027 = cls.chart.ref('om_cl_I_IR2C_2027')
        cls.tax_2028 = cls.chart.ref('om_cl_I_IR2C_2028')
        cls.journal = cls.env['account.journal'].create({
            'name': 'Fees', 'code': 'HON', 'type': 'purchase', 'company_id': cls.company.id,
            'l10n_latam_use_documents': False})
        cls.provider = cls.env['res.partner'].create({
            'name': 'Ana Pérez', 'vat': '11111111-1', 'country_id': cls.env.ref('base.cl').id,
            'l10n_cl_sii_taxpayer_type': '2'})
        cls.provider_b = cls.env['res.partner'].create({
            'name': 'Juan Soto', 'vat': '22222222-2', 'country_id': cls.env.ref('base.cl').id,
            'l10n_cl_sii_taxpayer_type': '2'})

    def bill(self, day, amount=1000000.0, tax=None, partner=None, post=True, context=None):
        move = self.env['account.move'].with_context(**(context or {})).create({
            'move_type': 'in_invoice', 'journal_id': self.journal.id, 'partner_id': (partner or self.provider).id,
            'invoice_date': fields.Date.to_date(day),
            'invoice_line_ids': [Command.create({'name': 'Asesoría', 'quantity': 1, 'price_unit': amount,
                                                 'account_id': self.chart.ref('account_410130').id,
                                                 'tax_ids': [Command.set((tax or self.tax_2026).ids)]})],
        })
        if post:
            move.with_context(**(context or {})).action_post()
        return move

    def withheld(self, move):
        return -sum(move.line_ids.filtered(lambda line: line.tax_line_id).mapped('balance'))

    def test_taxes_of_2027_and_2028(self):
        """The 2027 and 2028 taxes are built like the 2026 tax of the localization: same group, account and grids."""
        self.assertEqual((self.tax_2027.amount, self.tax_2028.amount), (-16.0, -17.0))
        for tax in self.tax_2027 | self.tax_2028:
            self.assertEqual(tax.tax_group_id, self.tax_2026.tax_group_id)
            self.assertEqual(tax.l10n_cl_sii_code, 15)
            for kind in ('invoice', 'refund'):
                ours = tax.repartition_line_ids.filtered(lambda line: line.document_type == kind)
                theirs = self.tax_2026.repartition_line_ids.filtered(lambda line: line.document_type == kind)
                self.assertEqual(sorted(ours.mapped(lambda line: (line.repartition_type, line.account_id.id,
                                                                    tuple(line.tag_ids.ids)))),
                                 sorted(theirs.mapped(lambda line: (line.repartition_type, line.account_id.id,
                                                                     tuple(line.tag_ids.ids)))))

    def test_rate_follows_the_bill_date(self):
        """A bill of January 2027 carrying the 2026 tax gets the 2027 rate (16 %); a bill of December 2026 keeps
        15.25 %; moving a draft bill back to 2026 gives the 2026 tax again; 2029 keeps the 17 % of 2028."""
        january = self.bill('2027-01-15')
        self.assertEqual(january.invoice_line_ids.tax_ids, self.tax_2027)
        self.assertAlmostEqual(self.withheld(january), 160000.0)
        december = self.bill('2026-12-20', tax=self.tax_2027)
        self.assertEqual(december.invoice_line_ids.tax_ids, self.tax_2026)
        self.assertAlmostEqual(self.withheld(december), 152500.0)
        draft = self.bill('2027-03-01', post=False)
        self.assertEqual(draft.invoice_line_ids.tax_ids, self.tax_2027)
        draft.invoice_date = fields.Date.to_date('2026-11-30')
        self.assertEqual(draft.invoice_line_ids.tax_ids, self.tax_2026)
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=december.ids).create({
                'date': fields.Date.to_date('2027-01-10'), 'journal_id': self.journal.id})
        credit_note = self.env['account.move'].browse(reversal.refund_moves()['res_id'])
        credit_note.invoice_date = fields.Date.to_date('2027-01-10')
        self.assertEqual(credit_note.invoice_line_ids.tax_ids, self.tax_2026)
        later = self.bill('2029-02-01')
        self.assertEqual(later.invoice_line_ids.tax_ids, self.tax_2028)

    def test_posted_bills_untouched(self):
        """A posted bill keeps its withholding tax, whatever its date."""
        posted = self.bill('2027-02-10', context={KEEP: True}).with_context(**{KEEP: False})
        self.assertEqual(posted.invoice_line_ids.tax_ids, self.tax_2026)
        posted._om_cl_sync_honorarios()
        posted.write({'ref': 'BHE 15'})
        self.assertEqual(posted.invoice_line_ids.tax_ids, self.tax_2026)
        self.assertAlmostEqual(self.withheld(posted), 152500.0)

    def test_register_and_dj1879(self):
        """The register lists the posted bills with the withholding; the month total is F29 code 151; the DJ 1879
        data adds up the year per provider, updated with the factors of the SII, and marks the months."""
        self.bill('2026-03-10', 1000000.0)
        self.bill('2026-03-20', 500000.0, partner=self.provider_b)
        self.bill('2026-07-05', 2000000.0)
        self.bill('2026-07-06', 400000.0, post=False)
        refund = self.env['account.move'].create({
            'move_type': 'in_refund', 'journal_id': self.journal.id, 'partner_id': self.provider.id,
            'invoice_date': fields.Date.to_date('2026-07-31'),
            'invoice_line_ids': [Command.create({'name': 'Anulación', 'quantity': 1, 'price_unit': 200000.0,
                                                 'account_id': self.chart.ref('account_410130').id,
                                                 'tax_ids': [Command.set(self.tax_2026.ids)]})],
        })
        refund.action_post()
        Report = self.env['om.l10n.cl.honorarios.report']
        self.assertEqual(Report._om_cl_total(self.company, fields.Date.to_date('2026-03-01'),
                                             fields.Date.to_date('2026-03-31')), 228750.0)
        self.assertEqual(Report._om_cl_total(self.company, fields.Date.to_date('2026-07-01'),
                                             fields.Date.to_date('2026-07-31')), 274500.0)
        self.env['om.l10n.cl.update.factor'].create([{'year': 2026, 'month': '3', 'factor': 1.04},
                                                     {'year': 2026, 'month': '7', 'factor': 1.02}])
        wizard = self.env['om.l10n.cl.dj1879'].create({'company_id': self.company.id, 'year': 2026})
        wizard.action_compute()
        line = wizard.line_ids.filtered(lambda line: line.partner_id == self.provider)
        self.assertEqual((line.gross, line.withheld), (2800000.0, 427000.0))
        self.assertEqual((line.m03, line.m07), (152500.0, 274500.0))
        self.assertEqual(line.updated, round(152500.0 * 1.04 + 274500.0 * 1.02))
        self.assertEqual(line._om_cl_months(), [3, 7])
        self.assertEqual((wizard.case_count, wizard.total_withheld), (2, 503250.0))
        self.assertFalse(wizard.missing_factors)
        header, rows, _totals = wizard._om_cl_table()
        row = next(row for row in rows if row[0] == '11111111-1')
        self.assertEqual(row[header.index('Period Mar')], 'X')
        self.assertEqual(row[header.index('Period Abr')], '')
