from odoo import api, fields, models

# the accounts of the Hungarian chart of accounts each item of the tax base takes
PREFIXES = {'91': 'sales', '92': 'sales', '93': 'sales', '94': 'sales', '814': 'goods', '815': 'services',
            '811': 'materials', '51': 'materials'}


class AccountAccount(models.Model):
    _inherit = 'account.account'

    om_hu_hipa_item = fields.Selection(
        [('sales', 'Net sales'), ('sales_less', 'Reduction of the net sales (royalties, excise duty...)'),
         ('goods', 'Cost of goods sold'), ('services', 'Intermediated services'),
         ('subcontractors', 'Performance of subcontractors'), ('materials', 'Cost of materials'),
         ('research', 'Direct cost of research and development'), ('none', 'Not in the tax base')],
        string='Local Business Tax Item',
        help="Hungary: the item of the local business tax this account goes to. Leave empty to follow the code of the "
             "Hungarian chart of accounts: 91 to 94 net sales, 814 cost of goods sold, 815 intermediated services, "
             "51 and 811 cost of materials.")

    @api.model
    def _om_hu_hipa_accounts(self, company):
        """{item: accounts} of a company, by the choice made on the account, else by its code."""
        result = {}
        for account in self.with_context(active_test=False).with_company(company).search(
                [('company_ids', 'in', company.ids), ('internal_group', 'in', ('income', 'expense'))]):
            item = account.om_hu_hipa_item or next(
                (value for prefix, value in PREFIXES.items() if (account.code or '').startswith(prefix)), None)
            if item and item != 'none':
                result[item] = result.get(item, self) | account
        return result
