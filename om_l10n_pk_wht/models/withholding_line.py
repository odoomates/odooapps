from odoo import fields, models


class AccountWithholdingLine(models.AbstractModel):
    _inherit = 'account.withholding.line'

    def _prepare_withholding_lines_commands(self, base_lines, company):
        """Pakistan: the income tax withheld from a payment follows the vendor on the payment date: the rate of the
        section for a vendor not on the Active Taxpayers List, the rate of an exemption certificate, or nothing when
        the vendor is exempt."""
        if company.account_fiscal_country_id.code == 'PK':
            date = self.env.context.get('om_pk_wht_date') or fields.Date.context_today(self)
            adapted = []
            for base_line in base_lines:
                taxes = base_line.get('tax_ids')
                partner = base_line.get('partner_id')
                if taxes and partner and any(taxes.mapped('om_pk_wht_section_id')):
                    new_taxes = self.env['account.tax']
                    for tax in taxes:
                        new_taxes |= tax._om_pk_wht_tax_for(partner, date)
                    base_line = dict(base_line, tax_ids=new_taxes)
                adapted.append(base_line)
            base_lines = adapted
        return super()._prepare_withholding_lines_commands(base_lines, company)
