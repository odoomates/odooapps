from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_ae_ct_rate = fields.Float(related='company_id.om_ae_ct_rate', readonly=False)
    om_ae_ct_band = fields.Monetary(related='company_id.om_ae_ct_band', readonly=False)
    om_ae_ct_sbr_threshold = fields.Monetary(related='company_id.om_ae_ct_sbr_threshold', readonly=False)
    om_ae_ct_sbr_last_date = fields.Date(related='company_id.om_ae_ct_sbr_last_date', readonly=False)
    om_ae_ct_loss_cap = fields.Float(related='company_id.om_ae_ct_loss_cap', readonly=False)
    om_ae_ct_interest_threshold = fields.Monetary(related='company_id.om_ae_ct_interest_threshold', readonly=False)
    om_ae_ct_interest_percent = fields.Float(related='company_id.om_ae_ct_interest_percent', readonly=False)
    om_ae_ct_qfzp_percent = fields.Float(related='company_id.om_ae_ct_qfzp_percent', readonly=False)
    om_ae_ct_qfzp_cap = fields.Monetary(related='company_id.om_ae_ct_qfzp_cap', readonly=False)
    om_ae_ct_tp_total = fields.Monetary(related='company_id.om_ae_ct_tp_total', readonly=False)
    om_ae_ct_tp_category = fields.Monetary(related='company_id.om_ae_ct_tp_category', readonly=False)
    om_ae_ct_tp_connected = fields.Monetary(related='company_id.om_ae_ct_tp_connected', readonly=False)
    om_ae_ct_master_file_revenue = fields.Monetary(related='company_id.om_ae_ct_master_file_revenue',
                                                   readonly=False)
    om_ae_ct_expense_account_id = fields.Many2one(related='company_id.om_ae_ct_expense_account_id', readonly=False)
    om_ae_ct_payable_account_id = fields.Many2one(related='company_id.om_ae_ct_payable_account_id', readonly=False)
    om_ae_ct_journal_id = fields.Many2one(related='company_id.om_ae_ct_journal_id', readonly=False)
