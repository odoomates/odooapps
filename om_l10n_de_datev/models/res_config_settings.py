from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_datev_consultant_number = fields.Integer(related='company_id.om_datev_consultant_number', readonly=False)
    om_datev_client_number = fields.Integer(related='company_id.om_datev_client_number', readonly=False)
    om_datev_account_length = fields.Integer(related='company_id.om_datev_account_length', readonly=False)
    om_datev_lock_batch = fields.Boolean(related='company_id.om_datev_lock_batch', readonly=False)
    om_datev_personal_accounts = fields.Boolean(related='company_id.om_datev_personal_accounts', readonly=False)
    om_datev_auto_account_ids = fields.Many2many(related='company_id.om_datev_auto_account_ids', readonly=False)
