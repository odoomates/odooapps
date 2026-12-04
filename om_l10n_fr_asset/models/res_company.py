from odoo import models

# the French charts of accounts of l10n_fr_account (mainland, overseas departments, Monaco)
FRENCH_CHARTS = ('fr', 'fr_comp', 'fr_asso', 'mc', 'gf', 'gp', 'mq', 're', 'yt')

# the accounts of the French chart of accounts (PCG): (prefix, type, name, French name)
DEROGATORY_ACCOUNTS = {
    'derogatory': ('145', 'liability_non_current', 'Derogatory depreciation', 'Amortissements dérogatoires'),
    'expense': ('6872', 'expense_other',
                'Allowances to regulated provisions (fixed assets) - Derogatory depreciation',
                'Dotations aux provisions réglementées (immobilisations) - Amortissements dérogatoires'),
    'income': ('7872', 'income_other',
               'Reversals of regulated provisions (fixed assets) - Derogatory depreciation',
               'Reprises sur provisions réglementées (immobilisations) - Amortissements dérogatoires'),
}


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _get_derogatory_account(self, key):
        """ The account of the company whose code starts with the PCG number of `key` (see DEROGATORY_ACCOUNTS). """
        self.ensure_one()
        Account = self.env['account.account'].with_company(self)
        return Account.search([
            *Account._check_company_domain(self),
            ('code', '=like', DEROGATORY_ACCOUNTS[key][0] + '%'),
        ], order='code', limit=1)

    def _create_derogatory_accounts(self):
        """ Create the accounts 145, 6872 and 7872 the company does not have yet (the chart of accounts of Odoo has
        145 only), with a code as long as the codes of its chart. """
        lang_fr = self.env['res.lang']._lang_get('fr_FR')
        for company in self:
            Account = self.env['account.account'].with_company(company)
            digits = len(company._get_derogatory_account('derogatory').code or '') or 6
            for key, (prefix, account_type, name, name_fr) in DEROGATORY_ACCOUNTS.items():
                if company._get_derogatory_account(key):
                    continue
                account = Account.create({
                    'code': prefix.ljust(max(digits, len(prefix)), '0'),
                    'name': name,
                    'account_type': account_type,
                    'company_ids': [company.id],
                })
                if lang_fr and lang_fr.active:
                    account.update_field_translations('name', {'fr_FR': name_fr})
