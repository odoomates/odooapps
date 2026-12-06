from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .report_uk import OmL10nUkMapping, is_earnings
from .uk import BS_CATEGORIES, FUNCTIONS, LABELS, OPERATING, PL_CATEGORIES


class OmL10nUkAccountMap(models.Model):
    """Where an account, or the accounts whose code starts with a prefix, go in the UK statements of a company:
    for the accounts the UK chart of accounts does not place (a chart of its own, accounts added later), or to
    place them elsewhere (e.g. the part of a loan due after more than one year)."""
    _name = 'om.l10n.uk.account.map'
    _description = 'UK Statements Account Mapping'
    _order = 'company_id, code_prefix, account_id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 ondelete='cascade')
    account_id = fields.Many2one('account.account', string="Account", check_company=True, ondelete='cascade',
                                 domain="[('account_type', '!=', 'off_balance')]")
    code_prefix = fields.Char(
        string="Code Prefix", help="All the accounts whose code starts with this prefix, when they are not mapped "
                                   "one by one; the longest prefix wins.")
    category = fields.Selection(
        selection=lambda self: [(key, str(LABELS[key])) for key in BS_CATEGORIES + PL_CATEGORIES],
        string="Statement Item", required=True,
        help="For a balance sheet account, the sub-item of Balance Sheet Format 1; for an income or expense "
             "account, its nature (the item of Profit and Loss Format 2).")
    function = fields.Selection(
        selection=lambda self: [(key, str(LABELS[key])) for key in FUNCTIONS],
        string="Function (Format 1)",
        help="For an operating expense: the item of Profit and Loss Format 1 it goes to.")
    note = fields.Char(string="Note")

    _account_unique = models.Constraint('UNIQUE(company_id, account_id)', "An account is mapped once per company.")
    _prefix_unique = models.Constraint('UNIQUE(company_id, code_prefix)', "A code prefix is mapped once per company.")

    @api.constrains('account_id', 'code_prefix', 'category', 'function')
    def _check_target(self):
        for row in self:
            if bool(row.account_id) == bool((row.code_prefix or '').strip()):
                raise ValidationError(self.env._("Map either an account or a code prefix."))
            if row.function and row.category not in OPERATING:
                raise ValidationError(self.env._("Only an operating expense has a function."))
            if row.account_id:
                earnings = is_earnings(row.account_id)
                if earnings and row.category not in PL_CATEGORIES:
                    raise ValidationError(self.env._(
                        "%(account)s is an income or expense account: map it to an item of the profit and loss "
                        "account.", account=row.account_id.display_name))
                if not earnings and row.category not in BS_CATEGORIES:
                    raise ValidationError(self.env._(
                        "%(account)s is a balance sheet account: map it to an item of the balance sheet.",
                        account=row.account_id.display_name))

    @api.model
    def _uk_unmapped_accounts(self, company):
        """The accounts of ``company`` that only their type places in the statements."""
        mapping = OmL10nUkMapping(self.env, company)
        accounts = self.env['account.account'].with_company(company).search([
            ('company_ids', 'in', company.id), ('account_type', '!=', 'off_balance'),
        ])
        return accounts.filtered(lambda account: mapping.rule(account, account.code or '')[1] == 'type')

    def action_add_unmapped(self):
        """Add a line for each unmapped account of the company, with the item its type gives, to check and
        change."""
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._("Only accounting administrators can change the UK statements mapping."))
        company = self.env.company
        mapping = OmL10nUkMapping(self.env, company)
        vals_list = []
        for account in self._uk_unmapped_accounts(company):
            rule = mapping.rule(account, account.code or '')[0]
            if isinstance(rule, tuple) and rule[0] in PL_CATEGORIES:
                category, function = rule[0], rule[1] if rule[0] in OPERATING else False
            else:
                category, function = (rule[0] if isinstance(rule, tuple) else rule), False
            vals_list.append({'company_id': company.id, 'account_id': account.id, 'category': category,
                              'function': function, 'note': self.env._("Added from its type: to check")})
        rows = self.create(vals_list)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success' if rows else 'info',
                'message': self.env._("%(count)s unmapped accounts added: check their item.", count=len(rows))
                if rows else self.env._("Every account is mapped."),
                'next': {'type': 'ir.actions.act_window_close'} if not rows else {
                    'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
