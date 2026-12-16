from odoo import fields, models

from odoo.addons.base.models.res_partner import _tz_get


class CrmTeam(models.Model):
    _inherit = 'crm.team'

    om_response_calendar_id = fields.Many2one(
        'resource.calendar', string='Working Hours',
        domain="[('company_id', 'in', (company_id, False))] if company_id else []",
        help="The reply time of the leads of this team counts these hours only, without the public holidays. Empty: "
             "the working hours of the company.")
    om_response_tz = fields.Selection(
        _tz_get, string='Timezone', help="Where the team works. Empty: the timezone of the company.")

    def _om_response_calendar(self, company):
        """ (the working hours, the timezone) of a lead of this team, or of
        no team, in ``company``. """
        company = company or self.company_id or self.env.company
        return (self.sudo().om_response_calendar_id or company.sudo().resource_calendar_id,
                self.om_response_tz or company.sudo().tz or 'UTC')
