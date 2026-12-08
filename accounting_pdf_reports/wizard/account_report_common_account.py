from odoo import api, fields, models


class AccountCommonAccountReport(models.TransientModel):
    _name = 'account.common.account.report'
    _inherit = "account.common.report"
    _description = 'Account Common Account Report'

    display_account = fields.Selection([('all', 'All'), 
                                        ('movement', 'With movements'),
                                        ('not_zero', 'With balance is not equal to 0'), ],
                                       string='Display Accounts',
                                       required=True, default='movement')
    analytic_account_ids = fields.Many2many('account.analytic.account', 
                                            string='Analytic Accounts')
    account_ids = fields.Many2many('account.account', string='Accounts')
    partner_ids = fields.Many2many('res.partner', string='Partners')
    account_kind = fields.Selection([('all', 'All accounts'),
                                     ('receivable_payable', 'Receivable and payable'),
                                     ('receivable', 'Receivable only'),
                                     ('payable', 'Payable only')],
                                    string='Account Types', required=True, default='all')
    account_code_from = fields.Char(string='Account Code From',
                                    help="Only the accounts whose code comes at or after this one (compared as text).")
    account_code_to = fields.Char(string='Account Code To',
                                  help="Only the accounts whose code comes at or before this one (compared as text); "
                                       "the codes starting with it are included: up to 4 includes 4000 and 4999.")

    def pre_print_report(self, data):
        data['form'].update(self.read(['display_account'])[0])
        data['form'].update({
            'analytic_account_ids': self.analytic_account_ids.ids,
            'partner_ids': self.partner_ids.ids,
            'account_ids': self.account_ids.ids,
            'account_kind': self.account_kind or 'all',
            'account_code_from': (self.account_code_from or '').strip(),
            'account_code_to': (self.account_code_to or '').strip(),
        })
        return data
