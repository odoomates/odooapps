from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .syscohada import bilan_side, mapping_selection


class OmL10nOhadaAccountMap(models.Model):
    """Where an account, or the accounts whose code starts with a prefix, go in the SYSCOHADA statements of a
    company, for the accounts the SYSCOHADA numbering does not place (codes of their own) or that a company wants
    on another line."""
    _name = 'om.l10n.ohada.account.map'
    _description = 'SYSCOHADA Statement Mapping'
    _order = 'company_id, code_prefix, account_id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 ondelete='cascade')
    account_id = fields.Many2one('account.account', check_company=True, ondelete='cascade',
                                 domain="[('account_type', '!=', 'off_balance')]")
    code_prefix = fields.Char(
        help="All the accounts whose code starts with this prefix, when they are not mapped "
                                   "one by one; the longest prefix wins.")
    line = fields.Selection(
        selection=lambda self: mapping_selection(), string="Statement Line", required=True,
        help="The line of the Bilan (gross, or depreciation and impairment with (-)) for a balance sheet account, "
             "the line of the Compte de résultat for an income or expense account. The Tableau des flux de "
             "trésorerie follows the Bilan line.")
    note = fields.Char()

    _account_unique = models.Constraint('UNIQUE(company_id, account_id)', "An account is mapped once per company.")
    _prefix_unique = models.Constraint('UNIQUE(company_id, code_prefix)', "A code prefix is mapped once per company.")

    @api.constrains('account_id', 'code_prefix', 'line')
    def _check_target(self):
        for row in self:
            if bool(row.account_id) == bool((row.code_prefix or '').strip()):
                raise ValidationError(self.env._("Map either an account or a code prefix."))
            if row.account_id:
                earnings = not row.account_id.include_initial_balance
                income_line = row.line[:1] in ('T', 'R')
                if earnings and not income_line:
                    raise ValidationError(self.env._(
                        "%(account)s is an income or expense account: map it to a line of the Compte de résultat.",
                        account=row.account_id.display_name))
                if not earnings and income_line:
                    raise ValidationError(self.env._(
                        "%(account)s is a balance sheet account: map it to a line of the Bilan.",
                        account=row.account_id.display_name))

    @api.model
    def _om_ohada_unmapped_accounts(self, company):
        """The accounts of ``company`` that only their type places in the statements."""
        mapping = self.env['om.l10n.ohada.report']._ohada_mapping_for(company)
        accounts = self.env['account.account'].with_company(company).search([
            ('company_ids', 'in', company.id), ('account_type', 'not in', ('off_balance', 'equity_unaffected')),
        ])
        return accounts.filtered(lambda account: mapping.rule(account, account.code or '')[1] == 'type')

    def action_add_unmapped(self):
        """Add a line for each unmapped account of the company, with the line its type gives, to check and
        change."""
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._("Only accounting administrators can change the SYSCOHADA mapping."))
        company = self.env.company
        mapping = self.env['om.l10n.ohada.report']._ohada_mapping_for(company)
        accounts = self._om_ohada_unmapped_accounts(company)
        values = []
        for account in accounts:
            rule = mapping.rule(account, account.code or '')[0]
            if isinstance(rule, tuple):
                line = rule[0]
            else:
                line, column = bilan_side(rule, 1.0) if rule[:1] not in ('T', 'R') else (rule, '')
                line = '%s:A' % line if column == 'depreciation' else line
            values.append({'company_id': company.id, 'account_id': account.id, 'line': line,
                           'note': self.env._("Added from its type: to check")})
        rows = self.create(values)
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
