from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_intrastat_transaction_id = fields.Many2one(
        related='company_id.om_intrastat_transaction_id', readonly=False)
    om_intrastat_transport_mode = fields.Selection(
        related='company_id.om_intrastat_transport_mode', readonly=False)
    om_intrastat_region = fields.Char(related='company_id.om_intrastat_region', readonly=False)
    om_intrastat_credit_note_mode = fields.Selection(
        related='company_id.om_intrastat_credit_note_mode', readonly=False)
