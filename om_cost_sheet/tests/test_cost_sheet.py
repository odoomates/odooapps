from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, HttpCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestCostSheet(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.estimator = new_test_user(cls.env, 'cs_user', 'om_cost_sheet.group_cost_sheet_user')
        cls.manager = new_test_user(cls.env, 'cs_manager', 'om_cost_sheet.group_cost_sheet_manager')
        cls.salesman = new_test_user(cls.env, 'cs_salesman', 'sales_team.group_sale_salesman_all_leads')
        cls.hour = cls.env.ref('uom.product_uom_hour')
        cls.minute = cls.env.ref('uom.product_uom_minute', raise_if_not_found=False) or cls.hour
        cls.partner = cls.env['res.partner'].create({'name': 'Cost customer'})
        cls.box, cls.board, cls.worker = cls.env['product.product'].create([
            {'name': 'Box', 'list_price': 99, 'taxes_id': False},
            {'name': 'Board', 'standard_price': 4},
            {'name': 'Worker', 'type': 'service', 'uom_id': cls.hour.id, 'standard_price': 20},
        ])
        cls.sheet = cls.env['om.cost.sheet'].with_user(cls.estimator).create({
            'title': 'Printed box', 'partner_id': cls.partner.id, 'product_id': cls.box.id, 'quantity': 100,
            'line_ids': [
                Command.create({'product_id': cls.board.id, 'quantity': 2, 'wastage': 10}),
                Command.create({'product_id': cls.worker.id, 'quantity': 0.1}),
                Command.create({'name': 'Setup', 'cost_type': 'machine', 'basis': 'job', 'quantity': 2,
                                'product_uom_id': cls.hour.id, 'cost_unit': 50}),
                Command.create({'name': 'Sheet of 8', 'cost_type': 'machine', 'basis': 'batch', 'batch_size': 8,
                                'product_uom_id': cls.hour.id, 'quantity': 0.5, 'cost_unit': 50}),
            ],
            'overhead_ids': [
                Command.create({'name': 'Labour', 'method': 'labour_hour', 'rate': 3, 'sequence': 1}),
                Command.create({'name': 'Machine', 'method': 'machine_hour', 'rate': 2, 'sequence': 2}),
                Command.create({'name': 'Office', 'method': 'percent', 'base': 'total', 'rate': 10, 'sequence': 3}),
                Command.create({'name': 'Handling', 'method': 'percent', 'base': 'material', 'rate': 5, 'sequence': 4}),
                Command.create({'name': 'Pallet', 'method': 'fixed', 'rate': 7, 'sequence': 5}),
                Command.create({'name': 'Label', 'method': 'unit', 'rate': 0.05, 'sequence': 6}),
            ],
            'break_ids': [Command.create({'quantity': 1000})],
        })

    def test_costs(self):
        sheet = self.sheet
        self.assertEqual(sheet.line_ids.mapped('cost_type'), ['material', 'labour', 'machine', 'machine'])
        # 100 * 2 * 1.1 * 4; 10 h * 20; 2 h * 50; 13 batches * 0.5 h * 50
        self.assertEqual(sheet.line_ids.mapped('subtotal'), [880, 200, 100, 325])
        self.assertEqual(sheet.amount_direct, 1505)
        # 10 h * 3; 8.5 h * 2; 10% of 1552; 5% of 880; 7; 100 * 0.05
        self.assertEqual(sheet.overhead_ids.mapped('amount'), [30, 17, 155.2, 44, 7, 5])
        self.assertAlmostEqual(sheet.amount_cost, 1763.2)
        self.assertAlmostEqual(sheet.unit_cost, 17.632, places=2)
        self.assertAlmostEqual(sheet.price_unit, 22.04)
        self.assertAlmostEqual(sheet.markup_percent, 25)
        # 8800 + 2000 + 100 + 3125 = 14025; 300 + 129 + 1445.4 + 440 + 7 + 50
        self.assertAlmostEqual(sheet.break_ids.amount_cost, 16396.4)
        self.assertAlmostEqual(sheet.break_ids.price_unit, 20.5)
        sheet.quantity = 1000
        self.assertAlmostEqual(sheet.amount_cost, sheet.break_ids.amount_cost)

    def test_price_methods(self):
        sheet = self.sheet
        sheet.write({'price_method': 'margin', 'price_rate': 20})
        self.assertAlmostEqual(sheet.price_unit, 22.04)
        self.assertAlmostEqual(sheet.margin_percent, 20)
        sheet.write({'price_method': 'fixed', 'price_fixed': 30})
        sheet.line_ids[0].quantity = 3
        self.assertEqual(sheet.price_unit, 30)
        self.assertAlmostEqual(sheet.margin, 3000 - sheet.amount_cost)
        self.assertEqual(sheet.break_ids.price_unit, 30)
        sheet.break_ids.price_fixed = 25
        self.assertEqual(sheet.break_ids.price_unit, 25)
        duplicate = sheet.copy({'price_method': 'markup', 'price_rate': 50, 'quantity': 1000})
        self.assertAlmostEqual(duplicate.price_unit, duplicate.unit_cost * 1.5, places=1)
        with self.assertRaises(ValidationError):
            sheet.write({'price_method': 'margin', 'price_rate': 100})

    def test_form_and_template(self):
        template = self.sheet.with_user(self.manager).copy({'is_template': True, 'title': 'Boxes'})
        self.assertFalse(template.name)
        with Form(self.env['om.cost.sheet'].with_user(self.estimator)) as form:
            form.template_id = template
            form.quantity = 100
            self.assertAlmostEqual(form.amount_cost, 1763.2)
            with form.line_ids.new() as line:
                line.product_id = self.board
                self.assertEqual(line.cost_unit, 4)
            self.assertGreater(form.amount_cost, 2163.2)
        sheet = form.record
        self.assertEqual(sheet.title, 'Boxes')
        self.assertTrue(sheet.name)
        self.assertEqual(len(sheet.line_ids), 5)
        self.assertEqual(sheet.line_ids[2:4].mapped('name'), ['Setup', 'Sheet of 8'])
        with self.assertRaises(AccessError):
            template.with_user(self.estimator).title = 'Mine'
        used = self.env['om.cost.sheet'].browse(template.with_user(self.estimator).action_use_template()['res_id'])
        self.assertFalse(used.is_template)
        self.assertAlmostEqual(used.amount_cost, 1763.2)

    def test_approval(self):
        sheet = self.sheet
        sheet.company_id.sudo().write({
            'om_cost_sheet_min_margin': 25, 'om_cost_sheet_approver_id': self.manager.id})
        sheet.action_confirm()
        self.assertEqual(sheet.state, 'to_approve')
        self.assertEqual(sheet.activity_ids.user_id, self.manager)
        with self.assertRaises(AccessError):
            sheet.action_approve()
        with self.assertRaises(UserError):
            sheet.state = 'approved'
        with self.assertRaises(UserError):
            sheet.line_ids[0].cost_unit = 1
        with self.assertRaises(UserError):
            sheet.line_ids[0].unlink()
        with self.assertRaises(UserError):
            self.env['om.cost.sheet.line'].with_user(self.estimator).create({'sheet_id': sheet.id, 'name': 'Late'})
        with self.assertRaises(UserError):
            sheet.price_fixed = 1
        sheet.with_user(self.manager).action_refuse()
        self.assertEqual(sheet.state, 'draft')
        self.assertFalse(sheet.activity_ids)
        sheet.price_rate = 40
        sheet.action_confirm()
        self.assertEqual(sheet.state, 'approved')
        # a later change of the cost of a product does not change what was approved
        cost = sheet.amount_cost
        self.board.standard_price = 40
        self.assertEqual(sheet.amount_cost, cost)
        forced = self.env['om.cost.sheet'].with_user(self.estimator).create({'title': 'Forced', 'state': 'approved'})
        self.assertEqual(forced.state, 'draft')

    def _quote(self, sheet, **values):
        wizard = self.env['om.cost.sheet.quote'].with_user(self.estimator).create({'sheet_id': sheet.id, **values})
        return self.env['sale.order'].browse(wizard.action_create()['res_id'])

    def test_quotation(self):
        sheet = self.sheet
        with self.assertRaises(UserError):
            self._quote(sheet)
        sheet.action_confirm()
        order = self._quote(sheet)
        line = order.order_line
        self.assertEqual((line.product_id, line.product_uom_qty, line.name), (self.box, 100, 'Printed box'))
        self.assertAlmostEqual(line.price_unit, 22.04)
        self.assertAlmostEqual(order.amount_untaxed, 2204)
        if 'purchase_price' in line._fields:
            self.assertAlmostEqual(line.purchase_price, 17.632)
        self._quote(sheet, order_id=order.id, break_id=sheet.break_ids.id)
        self.assertEqual(order.order_line.mapped('product_uom_qty'), [100, 1000])
        self.assertAlmostEqual(order.order_line[1].price_unit, 20.5)
        self.assertEqual(sheet.order_count, 1)
        line.product_uom_qty = 120
        self.assertAlmostEqual(line.price_unit, 22.04)
        self.assertEqual(order.with_user(self.estimator).action_view_om_cost_sheets()['res_id'], sheet.id)
        with self.assertRaises(UserError):
            sheet.action_draft()
        # the salesmen without access to the costs open the quotation, not the cost sheet
        with self.assertRaises(AccessError):
            line.with_user(self.salesman).read(['om_cost_sheet_id'])
        with Form(order.with_user(self.salesman)) as form:
            form.client_order_ref = 'PO'
        with self.assertRaises(AccessError):
            sheet.with_user(self.salesman).read(['title'])

    def test_quotation_taxes_and_currency(self):
        country = self.env.ref('base.be')
        group = self.env['account.tax.group'].create({'name': 'Cost taxes', 'country_id': country.id})
        included, excluded = self.env['account.tax'].create([
            {'name': 'Included 20', 'amount': 20, 'price_include_override': 'tax_included',
             'tax_group_id': group.id, 'country_id': country.id},
            {'name': 'Excluded 5', 'amount': 5, 'price_include_override': 'tax_excluded',
             'tax_group_id': group.id, 'country_id': country.id},
        ])
        self.box.taxes_id = included + excluded
        currency = self.env['res.currency'].create({
            'name': 'CST', 'symbol': 'c', 'rate_ids': [Command.create({'rate': 2, 'name': '2020-01-01'})]})
        pricelist = self.env['product.pricelist'].create({'name': 'CST', 'currency_id': currency.id})
        self.sheet.action_confirm()
        order = self.env['sale.order'].with_user(self.estimator).create({
            'partner_id': self.partner.id, 'pricelist_id': pricelist.id})
        self._quote(self.sheet, order_id=order.id)
        self.assertEqual(order.currency_id, currency)
        self.assertAlmostEqual(order.amount_untaxed, 4408, places=2)

    def test_revision(self):
        sheet = self.sheet
        sheet.action_confirm()
        self._quote(sheet)
        revision = self.env['om.cost.sheet'].with_user(self.estimator).browse(
            sheet.action_new_revision()['res_id'])
        self.assertEqual((sheet.state, sheet.active), ('superseded', False))
        self.assertEqual((revision.state, revision.revision, revision.name), ('draft', 2, sheet.name))
        self.assertEqual(revision.title, sheet.title)
        self.assertEqual(revision.line_ids.mapped('name'), sheet.line_ids.mapped('name'))
        self.assertEqual(revision.overhead_ids.mapped('name'), sheet.overhead_ids.mapped('name'))
        self.assertAlmostEqual(revision.amount_cost, sheet.amount_cost)
        self.assertEqual((revision.revision_count, sheet.revision_count), (2, 2))
        self.assertEqual(sheet.copy().revision, 1)
        with self.assertRaises(UserError):
            sheet.action_draft()

    def test_print_and_excel(self):
        html, _type = self.env['ir.actions.report']._render_qweb_html('om_cost_sheet.report_cost_sheet', self.sheet.ids)
        self.assertIn(b'Printed box', html)
        self.authenticate('cs_user', 'cs_user')
        response = self.url_open(f'/om_cost_sheet/xlsx/{self.sheet.id}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content[:2], b'PK')
        self.authenticate('cs_salesman', 'cs_salesman')
        with mute_logger('odoo.http'):
            response = self.url_open(f'/om_cost_sheet/xlsx/{self.sheet.id}')
        self.assertNotEqual(response.content[:2], b'PK')
