from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_sa_ifrs_standard = fields.Selection(related='company_id.om_sa_ifrs_standard', readonly=False)
    om_sa_amount_unit = fields.Selection(related='company_id.om_sa_amount_unit', readonly=False)
    om_sa_pl_presentation = fields.Selection(related='company_id.om_sa_pl_presentation', readonly=False)
    om_sa_labels = fields.Selection(related='company_id.om_sa_labels', readonly=False)
