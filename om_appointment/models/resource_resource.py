from odoo import models


class ResourceResource(models.Model):
    _inherit = 'resource.resource'

    def _check_access(self, operation):
        """An appointment manager sets up the rooms and other material resources. This adds to the
        rights that other applications give, where a record rule would limit them."""
        result = super()._check_access(operation)
        if not result or operation == 'read' or not self.env.user.has_group('om_appointment.group_appointment_manager'):
            return result
        records, error = result
        companies = self.env.companies
        records -= records.sudo().filtered(
            lambda resource: resource.resource_type == 'material' and resource.company_id <= companies
        )
        return (records, error) if records else None
