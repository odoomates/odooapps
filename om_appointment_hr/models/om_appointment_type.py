from odoo import fields, models


class OmAppointmentType(models.Model):
    _inherit = 'om.appointment.type'

    show_job = fields.Boolean(
        string="Show the Job Position", default=True, help="On the booking page, under the name of each person."
    )

    def _get_employees(self, users):
        """The employee of each user in the company of the appointment: ``{user id: hr.employee}``."""
        employees = (
            self.env['hr.employee']
            .sudo()
            .search([('user_id', 'in', users.ids), ('company_id', '=', self.company_id.id)], order='id desc')
        )
        return {employee.user_id.id: employee for employee in employees}

    def _get_public_job(self, user):
        employee = self.show_job and self._get_employees(user).get(user.id)
        return employee and employee.job_title or super()._get_public_job(user)

    def _get_work_resources(self, bookable):
        resources = super()._get_work_resources(bookable)
        if self.book_with == 'user':
            # the schedule of the contract and the time off are those of the employee
            resources.update(
                {user_id: employee.resource_id for user_id, employee in self._get_employees(bookable).items()}
            )
        return resources
