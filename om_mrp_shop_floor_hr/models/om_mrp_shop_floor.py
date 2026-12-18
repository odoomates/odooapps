import time

from odoo import api, models
from odoo.fields import Domain
from odoo.tools import consteq, hmac

# context key of the calls of the screen: the signed pass of the operator, '' when nobody signed in
PASS_KEY = 'om_shop_floor_operator'
PASS_HOURS = 12
OPERATOR_LIMIT = 60


class OmMrpShopFloor(models.AbstractModel):
    _inherit = 'om.mrp.shop.floor'

    # ------------------------------------------------------------------
    # The pass: given after a badge or a PIN, checked at every call
    # ------------------------------------------------------------------

    @api.model
    def _sign_pass(self, employee, expiry):
        """ `employee` as sudo. A new PIN or badge, or another user, ends the pass. """
        return hmac(self.env(su=True), 'om_mrp_shop_floor_hr.pass', (
            employee.id, expiry, self.env.uid, employee.pin or '', employee.barcode or ''))

    @api.model
    def _make_pass(self, employee):
        expiry = int(time.time()) + PASS_HOURS * 3600
        return f'{employee.id}-{expiry}-{self._sign_pass(employee, expiry)}'

    @api.model
    def _is_shop_floor(self):
        return PASS_KEY in self.env.context

    @api.model
    def _operator(self):
        """ The employee of the pass in the context; none when it is missing, forged or over. """
        Employee = self.env['hr.employee']
        parts = str(self.env.context.get(PASS_KEY) or '').split('-')
        if len(parts) != 3 or not parts[0].isdecimal() or not parts[1].isdecimal() or int(parts[1]) < time.time():
            return Employee
        employee = Employee.sudo().search(self._operator_domain() & Domain('id', '=', int(parts[0])))
        if not employee or not consteq(self._sign_pass(employee, int(parts[1])), parts[2]):
            return Employee
        return Employee.browse(employee.id)

    @api.model
    def _operator_domain(self):
        return Domain('company_id', 'in', self.env.companies.ids + [False])

    # ------------------------------------------------------------------
    # Sign in
    # ------------------------------------------------------------------

    @api.model
    def _signed_in(self, employee):
        return self._feedback('success', self.env._("%s signed in.", employee.name), operator={
            'id': employee.id,
            'name': employee.name,
            'pass': self._make_pass(employee),
        })

    @api.model
    def get_operators(self, search=''):
        """ The employees who can sign in with a PIN; the PIN itself stays on the server. """
        self._check_rights()
        domain = self._operator_domain() & Domain('pin', '!=', False)
        if search:
            domain &= Domain('name', 'ilike', search)
        employees = self.env['hr.employee'].sudo().search(domain, order='name, id', limit=OPERATOR_LIMIT)
        return [{'id': employee.id, 'name': employee.name} for employee in employees if employee.pin]

    @api.model
    def sign_in(self, employee_id, pin):
        self._check_rights()
        employee = self.env['hr.employee'].sudo().search(self._operator_domain() & Domain('id', '=', employee_id))
        if employee and employee._om_check_pin(pin):
            return self._signed_in(employee)
        if employee and employee._om_is_pin_locked():
            return self._feedback('error', self.env._(
                "Too many wrong PINs for %s. Use the badge, or wait a few minutes.", employee.name))
        return self._feedback('error', self.env._("Wrong PIN."))

    @api.model
    def scan(self, barcode, kind=False, job_id=False, target=False):
        """ A badge comes first, also while a lot is asked for: it must never become a lot number. """
        self._check_rights()
        badge = (barcode or '').strip()
        employee = self.env['hr.employee'].sudo().search(
            self._operator_domain() & Domain('barcode', '=', badge), limit=1) if badge else False
        if employee:
            return self._signed_in(employee)
        return super().scan(barcode, kind=kind, job_id=job_id, target=target)

    # ------------------------------------------------------------------
    # Work of the operator
    # ------------------------------------------------------------------

    @api.model
    def _own_timers(self, workorder):
        if not self._is_shop_floor():
            return super()._own_timers(workorder)
        employee = self._operator()
        if employee:
            return self._running_timers(workorder).filtered(lambda timer: timer.employee_id == employee)
        return super()._own_timers(workorder).filtered(lambda timer: not timer.employee_id)

    @api.model
    def _timer_name(self, timer):
        return timer.employee_id.sudo().name or super()._timer_name(timer)

    @api.model
    def _prepare_block_vals(self, workcenter, loss, description):
        return {
            **super()._prepare_block_vals(workcenter, loss, description),
            'employee_id': self._operator().id,
        }

    @api.model
    def _workcenter_data(self, workcenter):
        data = super()._workcenter_data(workcenter)
        data['operator_required'] = workcenter.om_operator_required
        return data

    @api.model
    def _run(self, kind, job_id, token, func):
        if self._is_shop_floor() and not self._operator():
            workorder, _production = self._get_job(kind, job_id)
            if self.env.context[PASS_KEY]:
                return self._feedback(
                    'error', self.env._("Your sign-in is over: use your badge or PIN again."), sign_out=True)
            if workorder.workcenter_id.om_operator_required:
                return self._feedback('warning', self.env._("Sign in first, with your badge or PIN."), sign_in=True)
        return super()._run(kind, job_id, token, func)
