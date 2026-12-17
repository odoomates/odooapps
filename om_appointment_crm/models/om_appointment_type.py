from odoo import fields, models


class OmAppointmentType(models.Model):
    _inherit = 'om.appointment.type'

    create_lead = fields.Boolean(
        string="Create an Opportunity", default=True, help="Each online booking creates an opportunity in the CRM."
    )
    lead_team_id = fields.Many2one(
        'crm.team', string="Sales Team", check_company=True, help="Empty: the team of the salesperson."
    )
