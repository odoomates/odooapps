from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestCostSheetProject(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, 'csp_user', 'om_cost_sheet.group_cost_sheet_user,project.group_project_manager')
        cls.goods, cls.service = cls.env['product.product'].create([
            {'name': 'Bricks'}, {'name': 'Roofer', 'type': 'service'}])
        cls.sheet = cls.env['om.cost.sheet'].with_user(cls.user).create({
            'title': 'Garage',
            'line_ids': [
                Command.create({'name': 'Bricks', 'cost_type': 'material', 'cost_unit': 1000}),
                Command.create({'name': 'Roof', 'cost_type': 'subcontract', 'cost_unit': 500})],
            'overhead_ids': [Command.create({'name': 'Site', 'rate': 10})]})
        cls.sheet.action_confirm()
        cls.sheet.action_create_project()
        cls.project = cls.sheet.project_id

    def _costs(self):
        return {
            kind: (estimate, actual, ordered) for kind, estimate, actual, ordered in
            self.env['om.cost.sheet.actual'].with_user(self.user)._read_group(
                [('project_id', '=', self.project.id)], ['cost_type'],
                ['estimate:sum', 'actual:sum', 'ordered:sum'])}

    def _item(self, amount, **values):
        return self.env['account.analytic.line'].create({
            'name': 'Item', 'account_id': self.project.account_id.id, 'amount': amount, **values})

    def test_estimate_and_actual(self):
        self.assertTrue(self.project.account_id)
        self.assertEqual(self.project.name, 'Garage')
        self._item(-700, product_id=self.goods.id, category='vendor_bill')
        self._item(50, product_id=self.goods.id, category='vendor_bill')
        self._item(-200, product_id=self.service.id, category='vendor_bill')
        fuel = self._item(-30)
        self._item(5000, product_id=self.service.id, category='invoice')
        self.assertEqual(self._costs(), {
            'material': (1000, 650, 0), 'subcontract': (500, 200, 0), 'other': (0, 30, 0), 'overhead': (150, 0, 0)})
        self.assertEqual(self.sheet.project_actual_cost, 880)
        fuel.om_cost_type = 'machine'
        self.assertEqual(self._costs()['machine'], (0, 30, 0))
        # a new revision takes the place of the earlier one
        self.sheet.action_new_revision()
        self.assertEqual(self._costs()['material'], (1000, 650, 0))
        self.assertEqual(self.project.with_user(self.user).om_cost_sheet_count, 1)

    def test_ordered(self):
        if 'purchase.order' not in self.env:
            self.skipTest("Purchase is not installed")
        order = self.env['purchase.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Yard'}).id,
            'order_line': [Command.create({
                'product_id': self.goods.id, 'product_qty': 10, 'price_unit': 40, 'tax_ids': False,
                'analytic_distribution': {str(self.project.account_id.id): 50}})]})
        self.assertEqual(self._costs()['material'], (1000, 0, 0))
        order.button_confirm()
        self.assertEqual(self._costs()['material'], (1000, 0, 200))

    def test_timesheet(self):
        if 'employee_id' not in self.env['account.analytic.line']._fields:
            self.skipTest("Timesheets is not installed")
        employee = self.env['hr.employee'].create({'name': 'Mason', 'hourly_cost': 25})
        self.project.allow_timesheets = True
        self.env['account.analytic.line'].create({
            'name': 'Walls', 'project_id': self.project.id, 'employee_id': employee.id, 'unit_amount': 4})
        self.assertEqual(self._costs()['labour'], (0, 100, 0))
