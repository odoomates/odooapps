from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_cis_contractor = fields.Boolean(
        string="CIS Contractor",
        help="The company pays subcontractors for construction work and deducts CIS from their labour.")
    om_cis_subcontractor = fields.Boolean(
        string="CIS Subcontractor",
        help="The company works as a subcontractor: its customers (contractors) deduct CIS from its invoices.")
    om_cis_employer_ref = fields.Char(
        string="Employer Reference",
        help="The employer PAYE reference HMRC gave the contractor (tax office number and reference, e.g. 123/AB456).")
    om_cis_accounts_office_ref = fields.Char(
        string="Accounts Office Reference",
        help="The 13-character reference used to pay HMRC (e.g. 123PA00012345).")
    om_cis_deductions_account_id = fields.Many2one(
        'account.account', string="CIS Deductions Payable",
        help="The account the CIS deducted from subcontractors goes to, until it is paid to HMRC.")
    om_cis_suffered_account_id = fields.Many2one(
        'account.account', string="CIS Deductions Suffered",
        help="The account of the CIS that contractors deducted from the company's invoices.")

    def _om_cis_taxes(self):
        """The CIS withholding taxes of the company (the taxes of the CIS tax group)."""
        self.ensure_one()
        return self.env['account.tax'].with_context(active_test=False).search([
            *self.env['account.tax']._check_company_domain(self),
            ('is_withholding_tax', '=', True),
            ('tax_group_id', '=', self._om_cis_tax_group().id),
        ]) if self._om_cis_tax_group() else self.env['account.tax']

    def _om_cis_tax_group(self):
        self.ensure_one()
        return self.env['account.chart.template'].with_company(self).ref('om_tax_group_cis', raise_if_not_found=False) \
            or self.env['account.tax.group']

    def _om_cis_tax(self, rate, use):
        """The CIS tax of ``rate`` (20 or 30) for ``use`` (purchase or sale); none for the gross status."""
        self.ensure_one()
        if not rate:
            return self.env['account.tax']
        return self._om_cis_taxes().filtered(
            lambda tax: tax.active and tax.type_tax_use == use and round(abs(tax.amount)) == rate)[:1]
