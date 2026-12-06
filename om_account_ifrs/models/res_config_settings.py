from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_ifrs_framework = fields.Selection(related='company_id.om_ifrs_framework', readonly=False)
    om_ifrs_expense_method = fields.Selection(related='company_id.om_ifrs_expense_method', readonly=False)
    om_ifrs_labels = fields.Selection(related='company_id.om_ifrs_labels', readonly=False)
