from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .ifrs import CATEGORY_LABELS, PL_CATEGORIES, category_side
from .report_sa import OmL10nSaMapping


class OmL10nSaAccountMap(models.Model):
    """Where an account, or the accounts whose code starts with a prefix, go in the IFRS statements of a Saudi
    company, for the accounts the Saudi chart of accounts does not place (a chart of accounts of its own, accounts
    added later) or that the company presents elsewhere."""
    _name = 'om.l10n.sa.account.map'
    _description = 'Saudi Statement Mapping'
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
        selection=lambda self: [(key, str(label)) for key, label in CATEGORY_LABELS.items()],
        string="Statement Line", required=True,
        help="The IFRS category of the account: it gives the line of the Statement of Financial Position or of the "
             "Statement of Profit or Loss, and the line of the Statement of Cash Flows.")
    note = fields.Char(string="Note")

    _account_unique = models.Constraint('UNIQUE(company_id, account_id)', "An account is mapped once per company.")
    _prefix_unique = models.Constraint('UNIQUE(company_id, code_prefix)', "A code prefix is mapped once per company.")

    @api.constrains('account_id', 'code_prefix', 'category')
    def _check_target(self):
        for row in self:
            if bool(row.account_id) == bool((row.code_prefix or '').strip()):
                raise ValidationError(self.env._("Map either an account or a code prefix."))
            if row.account_id:
                earnings = (not row.account_id.include_initial_balance
                            and row.account_id.account_type != 'equity_unaffected')
                if earnings and row.category not in PL_CATEGORIES:
                    raise ValidationError(self.env._(
                        "%(account)s is an income or expense account: map it to a line of the Statement of Profit "
                        "or Loss.", account=row.account_id.display_name))
                if not earnings and row.category in PL_CATEGORIES:
                    raise ValidationError(self.env._(
                        "%(account)s is an account of the Statement of Financial Position: map it to one of its "
                        "lines.", account=row.account_id.display_name))

    @api.model
    def _om_sa_unmapped_accounts(self, company):
        """The accounts of ``company`` that only their type places in the statements."""
        mapping = OmL10nSaMapping(self.env, company)
        accounts = self.env['account.account'].with_company(company).search([
            ('company_ids', 'in', company.id), ('account_type', '!=', 'off_balance'),
        ])
        return accounts.filtered(lambda account: mapping.rule(account, account.code or '')[1] == 'type')

    def action_add_unmapped(self):
        """Add a line for each unmapped account of the company, with the line its type gives, to check and
        change."""
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._("Only accounting administrators can change the statement mapping."))
        company = self.env.company
        mapping = OmL10nSaMapping(self.env, company)
        accounts = self._om_sa_unmapped_accounts(company)
        rows = self.create([{
            'company_id': company.id,
            'account_id': account.id,
            'category': category_side(mapping.rule(account, account.code or '')[0], 1.0),
            'note': self.env._("Added from its type: to check"),
        } for account in accounts])
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success' if rows else 'info',
                'message': self.env._("%(count)s unmapped accounts added: check their line.", count=len(rows))
                if rows else self.env._("Every account is mapped."),
                'next': {'type': 'ir.actions.act_window_close'} if not rows else {
                    'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
