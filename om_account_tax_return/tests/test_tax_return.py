from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestTaxReturn(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.company = cls.company_data['company']
        cls.company.write({'vat': 'TEST123', 'om_tax_return_period': 'quarterly', 'om_tax_return_first_month': '1'})
        country = cls.company.account_fiscal_country_id
        cls.report = cls.env['account.report'].create({
            'name': 'Test VAT Return',
            'root_report_id': cls.env.ref('account.generic_tax_report').id,
            'country_id': country.id,
        })
        Line = cls.env['account.report.line']
        section = Line.create({'report_id': cls.report.id, 'name': 'Sales and purchases', 'sequence': 1})

        def line(code, name, sequence, expressions, parent=section):
            return Line.create({
                'report_id': cls.report.id, 'parent_id': parent.id if parent else False, 'name': name,
                'code': code, 'sequence': sequence,
                'expression_ids': [Command.create({'label': label, 'engine': engine, 'formula': formula})
                                   for label, engine, formula in expressions],
            })

        cls.line_sales = line('tt_1', '1. Sales', 2, [('base', 'tax_tags', '-TT1B'), ('tax', 'tax_tags', '-TT1T')])
        cls.line_purchases = line('tt_2', '2. Purchases', 3, [('base', 'tax_tags', 'TT2B'),
                                                               ('tax', 'tax_tags', 'TT2T')])
        cls.line_due = line('tt_3', '3. Net tax due', 4, [('tax', 'aggregation', 'tt_1.tax - tt_2.tax')],
                            parent=None)
        Tag = cls.env['account.account.tag']

        def tags(name):
            return Tag._get_tax_tags(name, country.id)

        def tax(name, type_tax_use, base, tax_tag):
            repartition = [
                Command.create({'repartition_type': 'base', 'tag_ids': [Command.set(tags(base).ids)]}),
                Command.create({'repartition_type': 'tax', 'tag_ids': [Command.set(tags(tax_tag).ids)]}),
            ]
            return cls.env['account.tax'].create({
                'name': name, 'amount': 10.0, 'type_tax_use': type_tax_use, 'company_id': cls.company.id,
                'invoice_repartition_line_ids': repartition, 'refund_repartition_line_ids': repartition,
            })

        cls.sale_tax = tax('Sale 10%', 'sale', 'TT1B', 'TT1T')
        cls.purchase_tax = tax('Purchase 10%', 'purchase', 'TT2B', 'TT2T')
        cls.untagged_tax = cls.env['account.tax'].create({'name': 'Out of scope 10%', 'amount': 10.0,
                                                          'company_id': cls.company.id})
        cls.invoice_a = cls.document('out_invoice', '2026-01-15', 1000.0, cls.sale_tax)
        cls.document('out_invoice', '2026-02-10', 500.0, cls.sale_tax)
        cls.document('in_invoice', '2026-03-05', 300.0, cls.purchase_tax)

    @classmethod
    def document(cls, move_type, date, amount, tax, post=True, partner=None):
        move = cls.env['account.move'].create({
            'move_type': move_type, 'partner_id': (partner or cls.partner_a).id,
            'invoice_date': fields.Date.to_date(date), 'date': fields.Date.to_date(date),
            'invoice_line_ids': [Command.create({'name': 'Goods', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(tax.ids)]})],
        })
        if post:
            move.action_post()
        return move

    def new_return(self, **values):
        return self.env['om.tax.return'].create({
            'company_id': self.company.id, 'report_id': self.report.id, 'period_type': 'quarterly',
            'date_from': '2026-01-01', **values})

    def box(self, tax_return, report_line):
        return tax_return.line_ids.filtered(lambda line: line.report_line_id == report_line)

    def test_compute_reads_the_books(self):
        tax_return = self.new_return()
        tax_return.action_compute()
        sales, purchases, due = (self.box(tax_return, line) for line in (
            self.line_sales, self.line_purchases, self.line_due))
        self.assertRecordValues(sales | purchases | due, [
            {'box': '1', 'base': 1500.0, 'tax': 150.0, 'is_input': True},
            {'box': '2', 'base': 300.0, 'tax': 30.0, 'is_input': True},
            {'box': '3', 'base': 0.0, 'tax': 120.0, 'is_input': False},
        ])
        self.assertEqual(tax_return.tax_due, 120.0)
        self.assertEqual(self.box(tax_return, self.line_sales.parent_id).display_type, 'line_section')
        self.assertEqual(tax_return.date_to, fields.Date.to_date('2026-03-31'))
        self.assertEqual(tax_return.date_due, fields.Date.to_date('2026-04-30'))
        items = self.env['account.move.line'].search(sales.action_open_items()['domain'])
        self.assertEqual(len(items), 4)

    def test_adjustments_and_figures_changed_by_hand_stay(self):
        tax_return = self.new_return()
        tax_return.action_compute()
        sales, purchases, due = (self.box(tax_return, line) for line in (
            self.line_sales, self.line_purchases, self.line_due))
        self.env['om.tax.return.adjustment'].create({'return_id': tax_return.id, 'line_id': sales.id,
                                                     'reason': 'correction', 'tax': 10.0})
        self.assertEqual((sales.tax, due.tax), (160.0, 130.0))
        purchases.tax = 25.0
        self.assertTrue(purchases.is_manual)
        self.assertEqual(due.tax, 135.0)
        # new books: the adjustment and the figure changed by hand stay, the totals follow
        self.document('out_invoice', '2026-03-20', 100.0, self.sale_tax)
        tax_return.action_compute()
        self.assertRecordValues(sales | purchases | due, [
            {'books_tax': 160.0, 'computed_tax': 170.0, 'tax': 170.0, 'is_manual': False},
            {'books_tax': 30.0, 'computed_tax': 30.0, 'tax': 25.0, 'is_manual': True},
            {'books_tax': 130.0, 'computed_tax': 145.0, 'tax': 145.0, 'is_manual': False},
        ])
        purchases.action_reset_to_computed()
        self.assertEqual((purchases.tax, due.tax), (30.0, 140.0))
        with self.assertRaises(UserError):
            due.tax = 1.0
        with self.assertRaises(ValidationError):
            self.env['om.tax.return.adjustment'].create({'return_id': tax_return.id, 'line_id': due.id,
                                                         'tax': 5.0})

    def test_periods(self):
        self.company.om_tax_return_first_month = '2'
        tax_return = self.new_return(date_from='2026-02-01')
        self.assertEqual(tax_return.date_to, fields.Date.to_date('2026-04-30'))
        with self.assertRaises(ValidationError):
            self.new_return(date_from='2026-03-01')
        with self.assertRaises(ValidationError):
            self.new_return(date_from='2026-03-15', period_type='monthly')
        with self.assertRaises(ValidationError):
            self.new_return(date_from='2026-04-01', period_type='monthly')
        self.assertTrue(self.new_return(date_from='2026-05-01', period_type='monthly'))

    def test_checks(self):
        draft = self.document('out_invoice', '2026-02-20', 50.0, self.sale_tax, post=False)
        refund = self.document('out_refund', '2026-03-01', 100.0, self.sale_tax)
        untagged = self.document('out_invoice', '2026-03-02', 70.0, self.untagged_tax)
        self.company.vat = False
        tax_return = self.new_return()
        tax_return.action_compute()
        found = {(check.code, check.move_id) for check in tax_return.check_ids}
        self.assertIn(('draft', draft), found)
        self.assertIn(('refund_origin', refund), found)
        self.assertIn(('no_box', untagged), found)
        self.assertIn(('company_vat', self.env['account.move']), found)
        self.assertEqual(tax_return.error_count, 1)
        tax_return.check_ids.filtered(lambda check: check.move_id == refund).action_mark_reviewed()
        tax_return.action_run_checks()
        self.assertTrue(tax_return.check_ids.filtered(lambda check: check.move_id == refund).reviewed)

    def test_filing(self):
        tax_return = self.new_return()
        tax_return.action_compute()
        with self.assertRaises(UserError):
            tax_return.action_file()
        tax_return.write({'reference': 'REF-1', 'filing_date': '2026-04-20'})
        # the books changed since the return was computed
        late = self.document('out_invoice', '2026-03-25', 10.0, self.sale_tax)
        with self.assertRaises(UserError):
            tax_return.action_file()
        tax_return.action_compute()
        action = tax_return.action_file()
        self.assertEqual(tax_return.state, 'filed')
        self.assertEqual(action['res_model'], 'account.tax.closing.wizard')
        with self.assertRaises(UserError):
            tax_return.date_from = '2026-04-01'
        with self.assertRaises(UserError):
            self.box(tax_return, self.line_sales).tax = 1.0
        with self.assertRaises(UserError):
            tax_return.unlink()
        # an entry posted in the filed period afterwards is reported by the next return
        late.button_draft()
        late.action_post()
        self.env.flush_all()
        self.env.cr.execute("UPDATE account_move SET create_date = %s WHERE id = %s",
                            (fields.Datetime.add(tax_return.filed_on, hours=1), late.id))
        late.invalidate_recordset(['create_date'])
        next_return = self.new_return(date_from='2026-04-01')
        next_return.action_compute()
        self.assertIn(('after_filing', late), {(check.code, check.move_id) for check in next_return.check_ids})
        tax_return.action_draft()
        self.assertEqual(tax_return.state, 'draft')

    def test_filing_as_accountant(self):
        accountant = self.env['res.users'].create({
            'name': 'Tax Return Accountant',
            'login': 'tax_return_accountant',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('account.group_account_user').id,
            ])],
        })
        self.assertTrue(accountant.has_group('account.group_account_user'))
        self.assertFalse(accountant.has_group('account.group_account_manager'))

        tax_return = self.new_return().with_user(accountant)
        tax_return.action_compute()
        tax_return.write({
            'reference': 'REF-ACCOUNTANT',
            'filing_date': '2026-04-20',
        })

        result = tax_return.action_file()

        self.assertIs(result, True)
        self.assertEqual(tax_return.state, 'filed')

    def test_working_papers(self):
        tax_return = self.new_return()
        tax_return.action_compute()
        tax_return.action_export_xlsx()
        self.assertTrue(tax_return.xlsx_file)
        self.assertEqual(tax_return.xlsx_filename, 'Tax_Return_TEST123_202603.xlsx')
        data = tax_return._om_export_data()
        self.assertEqual(data['columns'], ['base', 'tax'])
        self.assertEqual(len([detail for detail in data['details'] if detail['box'] == '1']), 4)
        html = self.env['ir.actions.report']._render_qweb_html(
            'om_account_tax_return.report_tax_return', tax_return.ids)[0]
        self.assertIn(b'3. Net tax due', html)
