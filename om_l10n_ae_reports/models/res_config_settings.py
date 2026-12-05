from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_ae_framework = fields.Selection(related='company_id.om_ae_framework', readonly=False)
    om_ae_expense_method = fields.Selection(related='company_id.om_ae_expense_method', readonly=False)
