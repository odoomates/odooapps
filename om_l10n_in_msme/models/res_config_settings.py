from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_msme_warning_days = fields.Integer(related='company_id.om_msme_warning_days', readonly=False)
    om_msme_interest_account_id = fields.Many2one(related='company_id.om_msme_interest_account_id', readonly=False)
    om_msme_interest_journal_id = fields.Many2one(related='company_id.om_msme_interest_journal_id', readonly=False)
