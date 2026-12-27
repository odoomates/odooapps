from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_sdd_creditor_identifier = fields.Char(related='company_id.om_sdd_creditor_identifier', readonly=False)
    om_sdd_prenotification_email = fields.Boolean(related='company_id.om_sdd_prenotification_email', readonly=False)
    om_sdd_invoice_note = fields.Boolean(related='company_id.om_sdd_invoice_note', readonly=False)
    om_sdd_prenotification_days = fields.Integer(related='company_id.om_sdd_prenotification_days', readonly=False)
