from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # the last choices of the tax closing wizard, proposed again on the next closing
    om_tax_closing_journal_id = fields.Many2one(
        'account.journal', string='Tax Closing Journal', check_company=True, domain=[('type', '=', 'general')])
    om_tax_payable_account_id = fields.Many2one(
        'account.account', string='Tax Payable Account', check_company=True,
        help="Receives the tax owed for a closed period.")
    om_tax_receivable_account_id = fields.Many2one(
        'account.account', string='Tax Receivable Account', check_company=True,
        help="Receives the tax to be refunded for a closed period.")
    om_tax_carry_credit = fields.Boolean(
        string='Carry Forward the Tax Credit',
        help="A tax closing brings in the credit left on the Tax Receivable Account by the previous closings.")
    om_tax_closing_rounding = fields.Float(
        string='Round the Tax Due To', digits=(16, 4),
        help="The tax owed or to be refunded is rounded to this unit (1.0 for whole units), the difference going "
             "to the rounding accounts. 0 for no rounding.")
    om_tax_rounding_gain_account_id = fields.Many2one(
        'account.account', string='Tax Rounding Gain Account', check_company=True)
    om_tax_rounding_loss_account_id = fields.Many2one(
        'account.account', string='Tax Rounding Loss Account', check_company=True)

    # ------------------------------------------------------------------
    # Settings filled from the chart of accounts
    # ------------------------------------------------------------------

    def _om_prefill_values(self):
        """ {field name: value} a localization proposes for the settings of the company, from its chart of
        accounts (e.g. ``self._om_prefill_account('445510')``): override it, calling super. Only the empty
        settings are filled, and only with existing records. None by default. """
        self.ensure_one()
        return {}

    def _om_prefill_account(self, code):
        """ The account of the company with this code, or an empty recordset: never created """
        self.ensure_one()
        return self.env['account.account'].with_company(self).search([
            *self.env['account.account']._check_company_domain(self), ('code', '=', code)], limit=1)

    def _om_prefill_settings(self):
        """ Fill the empty settings of each company with the values its localization proposes; a value the
        user set is never changed. Called when a chart of accounts is loaded; a localization calls it for the
        existing companies when it is installed. """
        for company in self:
            values = {}
            for name, value in company._om_prefill_values().items():
                if name in company._fields and value and not company[name]:
                    values[name] = value.id if isinstance(value, models.BaseModel) else value
            if values:
                company.sudo().write(values)
