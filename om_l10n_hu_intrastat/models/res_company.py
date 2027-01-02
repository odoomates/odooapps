from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_hu_intrastat_value_arrival = fields.Boolean(
        string='Statistical Value of Arrivals',
        help="The arrivals of the company are above the threshold of the year for the statistical value (9 billion HUF "
             "in 2026).")
    om_hu_intrastat_value_dispatch = fields.Boolean(
        string='Statistical Value of Dispatches',
        help="The dispatches of the company are above the threshold of the year for the statistical value (15 billion "
             "HUF "
             "in 2026).")
    om_hu_intrastat_approver_id = fields.Many2one(
        'res.partner', string='Intrastat Approver', help="Who approves the questionnaires: name, job position, phone "
                                                         "and "
        "email are written on the preface.")
    om_hu_intrastat_contact_id = fields.Many2one(
        'res.partner', string='Intrastat Contact', help="Who fills in the questionnaires: name, phone and email are "
        "written on the preface.")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_hu_intrastat_value_arrival = fields.Boolean(
        related='company_id.om_hu_intrastat_value_arrival', readonly=False)
    om_hu_intrastat_value_dispatch = fields.Boolean(
        related='company_id.om_hu_intrastat_value_dispatch', readonly=False)
    om_hu_intrastat_approver_id = fields.Many2one(
        related='company_id.om_hu_intrastat_approver_id', readonly=False)
    om_hu_intrastat_contact_id = fields.Many2one(
        related='company_id.om_hu_intrastat_contact_id', readonly=False)
