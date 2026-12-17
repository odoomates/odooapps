from odoo import models


class AccountTaxClosingWizard(models.TransientModel):
    _inherit = 'account.tax.closing.wizard'

    def action_close(self):
        self.ensure_one()
        if self._om_uses_fiscal_rounding():
            report = self.env.ref('l10n_fr_account.tax_report', raise_if_not_found=False)
            if report:
                returns = self.env['om.tax.return'].search([
                    ('company_id', '=', self.company_id.id),
                    ('report_id', '=', report.id),
                    ('date_from', '=', self.date_from),
                    ('date_to', '=', self.date_to),
                ])
                returns._fr_require_credit_consistency()
        return super().action_close()
