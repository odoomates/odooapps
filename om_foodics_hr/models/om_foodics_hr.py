from odoo import Command, fields, models


class OmFoodicsEmployee(models.Model):
    """ A Foodics user (owner, cashier, waiter...) and its Odoo employee. """
    _name = 'om.foodics.employee'
    _inherit = 'om.foodics.binding'
    _description = 'Foodics User'

    record_id = fields.Many2one('hr.employee', string='Employee', ondelete='cascade', index=True)
    number = fields.Char(readonly=True, help="The user number in Foodics.")
    email = fields.Char(readonly=True)
    is_owner = fields.Boolean(string='Owner', readonly=True,
                              help="The owner of the business: manager access on every point of sale.")
    branch_ids = fields.Many2many('om.foodics.branch', string='Branches', readonly=True,
                                  help="The branches the user may work in, in Foodics.")
    owned = fields.Boolean(string='Made by the Import', readonly=True,
                           help="The employee was made by the import and follows Foodics. An employee of Odoo "
                                "linked by its e-mail or Foodics user number is not changed.")


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    foodics_user_number = fields.Char(
        readonly=True, copy=False, index='btree_not_null', groups='hr.group_hr_user',
        help="The number of the user in Foodics, filled by the staff import. The badge ID stays the one of "
             "the point of sale login.")


class OmFoodicsBackend(models.Model):
    _inherit = 'om.foodics.backend'

    last_staff_import = fields.Datetime(string='Staff Imported On', readonly=True, copy=False)
    employee_count = fields.Integer(compute='_compute_employee_count')

    def _compute_employee_count(self):
        counts = {backend.id: count for backend, count in self.env['om.foodics.employee']._read_group(
            [('backend_id', 'in', self.ids)], ['backend_id'], ['__count'])}
        for backend in self:
            backend.employee_count = counts.get(backend.id, 0)

    def action_open_employees(self):
        return self._fdk_action('om.foodics.employee', self.env._("Staff"), 'list')

    # ------------------------------------------------------------------
    # Operations, switch step and report
    # ------------------------------------------------------------------

    def _connector_operations(self):
        return super()._connector_operations() + [
            {'key': 'staff', 'label': self.env._("Import the staff"),
             'help': self.env._("The Foodics users as employees, allowed on the points of sale of their "
                                "branches.")},
        ]

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        if key == 'staff':
            self.ensure_one()
            self._fdk_check_active()
            return self._fdk_enqueue_staff()
        return super()._connector_run_operation(key, date_from=date_from, date_to=date_to, by=by)

    def _fdk_enqueue_staff(self):
        return self._connector_enqueue_once('_connector_job_import_staff', name=self.env._("Import the staff"))

    def action_import_staff(self):
        self._fdk_check_active()
        for backend in self:
            backend._fdk_enqueue_staff()
        return self._fdk_notify(self.env._("The staff import is queued."))

    def action_switch_people(self):
        result = super().action_switch_people()
        for backend in self:
            backend._fdk_enqueue_staff()
        return result

    def _fdk_report_models(self):
        return super()._fdk_report_models() + ['om.foodics.employee']

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------

    def _connector_job_import_staff(self, job):
        return job.backend._fdk_import_staff()

    def _fdk_import_staff(self):
        """ The Foodics users as employees (no PIN nor password is copied: set them in Odoo), then their
        access to the points of sale of their branches. """
        self.ensure_one()
        self._fdk_check_active()
        count = 0
        for data in self._fdk_client().list('users', {'include': 'branches'}):
            if not data.get('deleted_at') and self._fdk_employee(data):
                count += 1
        self._fdk_staff_access()
        self.with_context(om_foodics_switching=True).last_staff_import = fields.Datetime.now()
        return self.env._("%(count)s users imported", count=count)

    def _fdk_employee(self, data):
        """ The employee of the Foodics user ``data``: linked, found by work e-mail or Foodics user number,
        or created. The badge ID and the PIN are never written: they are the point of sale login. """
        Binding = self.env['om.foodics.employee']
        binding = Binding._connector_find(self, data['id'])
        employee = binding.record_id
        values = self._fdk_employee_values(data)
        owned = binding.owned
        if employee and owned:
            employee.sudo().write(values)
        elif not employee:
            employee = self._fdk_find_employee(data)
            if not employee:
                employee = self.env['hr.employee'].sudo().create({**values, 'company_id': self.company_id.id})
                owned = True
        number = str(data['number']) if data.get('number') else False
        if employee.sudo().foodics_user_number != number:
            employee.sudo().foodics_user_number = number
        branches = self.branch_ids.filtered(lambda b: b.external_id in {
            branch.get('id') for branch in data.get('branches') or []})
        Binding._connector_bind(self, data['id'], employee, {
            'name': values['name'], 'number': number, 'email': data.get('email') or False,
            'is_owner': bool(data.get('is_owner')), 'branch_ids': [Command.set(branches.ids)], 'owned': owned})
        return employee

    @staticmethod
    def _fdk_employee_values(data):
        values = {'name': data.get('name') or data.get('email') or data.get('number') or data['id']}
        if data.get('email'):
            values['work_email'] = data['email']
        if data.get('phone'):
            values['work_phone'] = data['phone']
        return values

    def _fdk_find_employee(self, data):
        """ The employee of the same work e-mail, else of the same Foodics user number (never the badge ID). """
        Employee = self.env['hr.employee'].sudo()
        company = [('company_id', 'in', [False, self.company_id.id])]
        if data.get('email'):
            employee = Employee.search([('work_email', '=ilike', data['email'])] + company, limit=1)
            if employee:
                return employee
        if data.get('number'):
            return Employee.search([('foodics_user_number', '=', str(data['number']))] + company, limit=1)
        return Employee

    def _fdk_staff_access(self):
        """ The employees may log in to the point of sale of their branches (the owners as managers). Only
        added: an employee allowed in Odoo stays allowed. """
        staff = self.env['om.foodics.employee'].search([('backend_id', '=', self.id), ('record_id', '!=', False)])
        for branch in self.branch_ids.filtered('record_id'):
            config = branch.record_id
            if config.has_active_session:
                continue
            owners = staff.filtered('is_owner').record_id
            cashiers = staff.filtered(lambda s, b=branch: not s.is_owner and b in s.branch_ids).record_id
            # an employee with a role in Odoo keeps it
            with_role = config.supervised_employee_ids | config.restrictive_employee_ids \
                | config.cashier_employee_ids | config.manager_employee_ids
            vals = {}
            if cashiers - with_role:
                vals['cashier_employee_ids'] = [Command.link(e.id) for e in cashiers - with_role]
            if owners - config.manager_employee_ids:
                vals['manager_employee_ids'] = [Command.link(e.id) for e in owners - config.manager_employee_ids]
            if vals:
                config.sudo().write(vals)

    # ------------------------------------------------------------------
    # Points of sale, sessions and orders
    # ------------------------------------------------------------------

    def _fdk_branch_config_vals(self, branch, warehouse):
        vals = super()._fdk_branch_config_vals(branch, warehouse)
        vals['module_pos_hr'] = True
        return vals

    def _fdk_order_includes(self):
        return f'{super()._fdk_order_includes()},creator,closer'

    def _fdk_staff_employee(self, user):
        """ The employee of the Foodics user ``user`` (an object with an id): linked, else found by e-mail
        or Foodics user number; none is created with the sales. """
        if not (user or {}).get('id'):
            return self.env['hr.employee']
        return self.env['om.foodics.employee']._fdk_record(self, user['id']) or self._fdk_find_employee(user)

    def _fdk_order_vals(self, data, vals, branch):
        vals = super()._fdk_order_vals(data, vals, branch)
        employee = self._fdk_staff_employee(data.get('closer')) or self._fdk_staff_employee(data.get('creator'))
        if employee:
            vals['employee_id'] = employee.id
        return vals

    def _fdk_session_opened(self, binding, till):
        res = super()._fdk_session_opened(binding, till)
        employee = self._fdk_staff_employee((till or {}).get('user'))
        if employee:
            binding.record_id.employee_id = employee
        return res
