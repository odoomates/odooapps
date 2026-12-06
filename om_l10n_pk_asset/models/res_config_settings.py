from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_pk_initial_allowance_rate = fields.Float(related='company_id.om_pk_initial_allowance_rate', readonly=False)
    om_pk_first_year_allowance_rate = fields.Float(
        related='company_id.om_pk_first_year_allowance_rate', readonly=False)
    om_pk_deferred_tax_rate = fields.Float(related='company_id.om_pk_deferred_tax_rate', readonly=False)
    om_pk_deferred_tax_journal_id = fields.Many2one(
        related='company_id.om_pk_deferred_tax_journal_id', readonly=False)
    om_pk_deferred_tax_liability_account_id = fields.Many2one(
        related='company_id.om_pk_deferred_tax_liability_account_id', readonly=False)
    om_pk_deferred_tax_asset_account_id = fields.Many2one(
        related='company_id.om_pk_deferred_tax_asset_account_id', readonly=False)
    om_pk_deferred_tax_expense_account_id = fields.Many2one(
        related='company_id.om_pk_deferred_tax_expense_account_id', readonly=False)
