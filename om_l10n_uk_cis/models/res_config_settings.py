from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_cis_contractor = fields.Boolean(related='company_id.om_cis_contractor', readonly=False)
    om_cis_subcontractor = fields.Boolean(related='company_id.om_cis_subcontractor', readonly=False)
    om_cis_employer_ref = fields.Char(related='company_id.om_cis_employer_ref', readonly=False)
    om_cis_accounts_office_ref = fields.Char(related='company_id.om_cis_accounts_office_ref', readonly=False)
