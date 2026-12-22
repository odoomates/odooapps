from odoo.tests import TransactionCase, tagged

from odoo.addons.om_foodics.tests.common import FoodicsCommon, mock_foodics, page

USERS = [
    # no e-mail: linked to the employee of the same Foodics user number
    {'id': 'u-1', 'name': 'Ali', 'number': '4101', 'email': None, 'phone': None, 'is_owner': False,
     'branches': [{'id': 'br-1'}], 'deleted_at': None},
    # linked to the employee of the same e-mail
    {'id': 'u-2', 'name': 'Huda Saleh', 'number': '4102', 'email': 'huda@example.com', 'phone': '0501111111',
     'is_owner': False, 'branches': [{'id': 'br-1'}, {'id': 'br-2'}], 'deleted_at': None},
    # made by the import
    {'id': 'u-3', 'name': 'Faisal', 'number': None, 'email': 'faisal@example.com', 'phone': None, 'is_owner': True,
     'branches': [], 'deleted_at': None},
    {'id': 'u-4', 'name': 'Gone', 'number': None, 'email': None, 'phone': None, 'is_owner': False,
     'branches': [{'id': 'br-1'}], 'deleted_at': '2026-11-01 10:00:00'},
]


@tagged('post_install', '-at_install')
class TestFoodicsStaff(FoodicsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # the test user of the accounting tests is not an HR officer
        cls.env.user.group_ids += cls.env.ref('hr.group_hr_user')
        Employee = cls.env['hr.employee']
        cls.ali = Employee.create({'name': 'Ali Hassan', 'foodics_user_number': '4101', 'company_id': cls.company.id})
        # the badge ID is the point of sale login: never matched nor written
        cls.badge = Employee.create({'name': 'Badge 4102', 'barcode': '4102', 'company_id': cls.company.id})
        cls.huda = Employee.create({'name': 'Huda', 'work_email': 'HUDA@example.com', 'company_id': cls.company.id})
        cls.connect()
        cls.import_menu()

    @classmethod
    def routes(cls, **kwargs):
        routes = super().routes(**kwargs)
        routes['GET users'] = page(USERS)
        return routes

    def import_staff(self):
        with mock_foodics(self.routes()) as fake:
            self.backend._fdk_import_staff()
        return fake

    def employee(self, external_id):
        return self.env['om.foodics.employee']._fdk_record(self.backend, external_id)

    def test_staff_and_access(self):
        olaya = self.branch().record_id
        olaya.supervised_employee_ids = self.huda
        fake = self.import_staff()
        self.assertEqual(next(c[2] for c in fake.calls if c[1] == 'users')['include'], 'branches')
        self.assertEqual(self.employee('u-1'), self.ali)
        self.assertEqual(self.employee('u-2'), self.huda)
        self.assertEqual(self.ali.name, 'Ali Hassan', "an employee of Odoo is not changed")
        faisal = self.employee('u-3')
        self.assertEqual((faisal.name, faisal.work_email, faisal.company_id), ('Faisal', 'faisal@example.com',
                                                                               self.company))
        self.assertFalse(self.employee('u-4'), "deleted in Foodics")
        self.assertEqual(self.huda.foodics_user_number, '4102', "filled by the import")
        self.assertFalse(faisal.foodics_user_number)
        self.assertEqual((self.badge.barcode, self.badge.foodics_user_number), ('4102', False))
        self.assertFalse((self.ali | self.huda | faisal).filtered('barcode'), "no badge ID written")
        malqa = self.branch('br-2').record_id
        self.assertTrue(olaya.module_pos_hr)
        self.assertIn(self.ali, olaya.cashier_employee_ids)
        self.assertNotIn(self.huda, olaya.cashier_employee_ids, "her role in Odoo is kept")
        self.assertIn(self.huda, olaya.supervised_employee_ids)
        self.assertNotIn(self.ali, malqa.cashier_employee_ids)
        self.assertIn(self.huda, malqa.cashier_employee_ids)
        self.assertIn(faisal, olaya.manager_employee_ids)
        self.assertIn(faisal, malqa.manager_employee_ids)
        # again: nothing made twice, an employee allowed by hand stays
        other = self.env['hr.employee'].create({'name': 'Odoo Only', 'company_id': self.company.id})
        olaya.cashier_employee_ids = [(4, other.id)]
        employees = self.env['hr.employee'].search_count([])
        self.import_staff()
        self.assertEqual(self.env['hr.employee'].search_count([]), employees)
        self.assertIn(other, olaya.cashier_employee_ids)
        self.assertEqual((self.ali.name, self.huda.work_phone), ('Ali Hassan', False), "still not changed")
        self.assertEqual(faisal.work_email, 'faisal@example.com')

    def test_badge_id_not_matched(self):
        users = [{**USERS[1], 'email': None}]
        routes = self.routes()
        routes['GET users'] = page(users)
        with mock_foodics(routes):
            self.backend._fdk_import_staff()
        employee = self.employee('u-2')
        self.assertTrue(employee)
        self.assertNotEqual(employee, self.badge, "the badge ID is not the Foodics user number")
        self.assertEqual((employee.foodics_user_number, employee.barcode), ('4102', False))
        self.assertEqual((self.badge.barcode, self.badge.foodics_user_number), ('4102', False))

    def test_cashier_on_orders_and_tills(self):
        self.import_staff()
        self.backend.session_mode = 'till'
        orders = self.sample()
        orders[0]['closer'] = {'id': 'u-1', 'name': 'Ali'}
        orders[1]['creator'] = {'id': 'u-2', 'name': 'Huda Saleh'}
        orders[2]['creator'] = {'id': 'u-9', 'name': 'Unknown', 'email': 'huda@example.com'}
        result, fake = self.import_day(orders=orders)
        params = next(c[2] for c in fake.calls if c[1] == 'orders')
        self.assertIn('creator', params['include'].split(','))
        self.assertIn('closer', params['include'].split(','))
        self.assertEqual(self.foodics_order('o-1').employee_id, self.ali)
        self.assertEqual(self.foodics_order('o-1').cashier, 'Ali Hassan')
        self.assertEqual(self.foodics_order('o-2').employee_id, self.huda)
        self.assertEqual(self.foodics_order('o-3').employee_id, self.huda, "found by e-mail")
        self.assertFalse(self.foodics_order('o-6').employee_id)
        till = self.env['om.foodics.session'].search([('backend_id', '=', self.backend.id),
                                                      ('external_id', '=', 'till:till-1')])
        self.assertEqual(till.record_id.employee_id, self.ali)

    def test_switch_people_queues_the_staff(self):
        self.backend.mode = 'switch'
        self.backend.action_switch_people()
        jobs = self.env['om.connector.job'].search(self.backend._connector_job_domain())
        self.assertIn('_connector_job_import_staff', jobs.mapped('method_name'))
        self.assertIn('om.foodics.employee', self.backend._fdk_report_models())


@tagged('post_install', '-at_install')
class TestFoodicsStaffUninstall(TransactionCase):

    def test_one_field_on_standard_models(self):
        """ Only the Foodics user number of the employees: removed with the app, the employees stay. """
        fields_of_app = self.env['ir.model.data'].search([
            ('module', '=', 'om_foodics_hr'), ('model', '=', 'ir.model.fields')]).mapped('res_id')
        # each module that extends a model also owns its id and display_name fields
        fields_ = self.env['ir.model.fields'].browse(fields_of_app).filtered(
            lambda f: f.name not in ('id', 'display_name'))
        self.assertEqual(fields_.filtered(lambda f: not f.model.startswith('om.foodics.')).mapped(
            lambda f: f'{f.model}.{f.name}'), ['hr.employee.foodics_user_number'])
