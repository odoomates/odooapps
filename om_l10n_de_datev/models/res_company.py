from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_datev_consultant_number = fields.Integer(
        string='DATEV Consultant Number',
        help="Beraternummer of the tax adviser in DATEV (1001 to 9999999).")
    om_datev_client_number = fields.Integer(
        string='DATEV Client Number',
        help="Mandantennummer of this company at the tax adviser (1 to 99999).")
    om_datev_account_length = fields.Integer(
        string='DATEV Account Length', default=4,
        help="Sachkontenlänge: number of digits of the general ledger accounts in DATEV (4 to 8). Personal "
             "accounts of customers and vendors have one digit more.")
    om_datev_lock_batch = fields.Boolean(
        string='Lock Exported Batches in DATEV', default=True,
        help="Festschreibung: DATEV locks the imported bookings. Only used for periods that are locked in Odoo; "
             "an export of an open period is never locked.")
    om_datev_personal_accounts = fields.Boolean(
        string='Personal Accounts for Customers and Vendors', default=True,
        help="Book receivables and payables on one DATEV personal account per customer (Debitor) and vendor "
             "(Kreditor), for the open item list (OPOS) in DATEV. Unticked, the general ledger accounts of Odoo "
             "are exported.")
    om_datev_auto_account_ids = fields.Many2many(
        'account.account', 'om_datev_company_auto_account_rel', 'company_id', 'account_id',
        string='DATEV Automatic Accounts',
        help="Accounts that compute the tax by themselves in DATEV (Automatikkonten). Bookings on them are exported "
             "gross without a tax key when Odoo booked the tax of the account, and with tax key 40 (cancels the "
             "automatic tax) when Odoo booked no tax. Ask your tax adviser which accounts are automatic in the "
             "client's chart.")

    @api.constrains('om_datev_consultant_number', 'om_datev_client_number', 'om_datev_account_length')
    def _check_om_datev_numbers(self):
        for company in self:
            if company.om_datev_consultant_number and not 1001 <= company.om_datev_consultant_number <= 9999999:
                raise ValidationError(_("The DATEV consultant number goes from 1001 to 9999999."))
            if company.om_datev_client_number and not 1 <= company.om_datev_client_number <= 99999:
                raise ValidationError(_("The DATEV client number goes from 1 to 99999."))
            if company.om_datev_account_length and not 4 <= company.om_datev_account_length <= 8:
                raise ValidationError(_("The DATEV account length goes from 4 to 8 digits."))

    def _om_datev_personal_range(self, kind):
        """ First and last personal account number: customers from 1 followed by zeros up to 69999..., vendors
        from 70000... (account length + 1 digits). """
        self.ensure_one()
        length = self.om_datev_account_length or 4
        base = 10 ** length
        if kind == 'customer':
            return base, 7 * base - 1
        return 7 * base, 10 * base - 1
