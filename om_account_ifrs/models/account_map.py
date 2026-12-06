from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .mapping import IfrsMapping


class OmIfrsAccountMap(models.Model):
    """Where an account, or the accounts whose code starts with a prefix, go in the IFRS statements of a company:
    for the accounts the chart of accounts does not place (a chart of accounts of its own, accounts added later),
    or to place them elsewhere."""
    _name = 'om.ifrs.account.map'
    _description = 'IFRS Statement Mapping'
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
        selection='_selection_category', string="Statement Line", required=True,
        help="The IFRS category of the account: it gives its line in the Statement of Financial Position or in "
             "the Statement of Profit or Loss, and in the Statement of Cash Flows.")
    function = fields.Selection(
        selection='_selection_function', string="Function",
        help="For the expenses split by function (employee benefits, depreciation, cost of goods and other "
             "operating expenses): their line in the Statement of Profit or Loss by function. Empty: the default "
             "of the line (general and administrative, cost of sales for the cost of goods).")
    note = fields.Char(string="Note")

    _account_unique = models.Constraint('UNIQUE(company_id, account_id)', "An account is mapped once per company.")
    _prefix_unique = models.Constraint('UNIQUE(company_id, code_prefix)', "A code prefix is mapped once per company.")

    @api.model
    def _selection_category(self):
        """The categories of every layout, those of the generic layout first."""
        labels = {}
        for layout in self.env['om.ifrs.report']._ifrs_all_layouts():
            for key, label in layout.CATEGORY_LABELS.items():
                labels.setdefault(key, label)
        return [(key, str(label)) for key, label in labels.items()]

    @api.model
    def _selection_function(self):
        labels = {}
        for layout in self.env['om.ifrs.report']._ifrs_all_layouts():
            for key, label in layout.FUNCTION_LABELS.items():
                labels.setdefault(key, label)
        return [(key, str(label)) for key, label in labels.items()]

    @api.constrains('account_id', 'code_prefix', 'category', 'function', 'company_id')
    def _check_target(self):
        Report = self.env['om.ifrs.report']
        for row in self:
            layout = Report._ifrs_layout_of(row.company_id)
            if bool(row.account_id) == bool((row.code_prefix or '').strip()):
                raise ValidationError(self.env._("Map either an account or a code prefix."))
            if row.category not in layout.CATEGORY_LABELS:
                raise ValidationError(self.env._(
                    "%(line)s is not a line of the statements of %(company)s.",
                    line=dict(self._fields['category']._description_selection(self.env)).get(row.category),
                    company=row.company_id.name))
            if row.function and (row.category not in layout.FUNCTION_DEFAULTS
                                 or row.function not in layout.FUNCTION_LABELS):
                raise ValidationError(self.env._(
                    "A function is given only to the expenses split by function: employee benefits, depreciation, "
                    "cost of goods and other operating expenses."))
            if row.account_id:
                earnings = IfrsMapping.is_earnings(row.account_id)
                if earnings and row.category not in layout.PL_CATEGORIES:
                    raise ValidationError(self.env._(
                        "%(account)s is an income or expense account: map it to a line of the Statement of Profit "
                        "or Loss.", account=row.account_id.display_name))
                if not earnings and row.category in layout.PL_CATEGORIES:
                    raise ValidationError(self.env._(
                        "%(account)s is a balance sheet account: map it to a line of the Statement of Financial "
                        "Position.", account=row.account_id.display_name))

    @api.model
    def _om_ifrs_unmapped_accounts(self, company):
        """The accounts of ``company`` that only their type places in the statements."""
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(company)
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
        mapping = self.env['om.ifrs.report']._ifrs_mapping_of(company)
        accounts = self._om_ifrs_unmapped_accounts(company)
        rows = self.create([{
            'company_id': company.id,
            'account_id': account.id,
            'category': mapping.layout.category_side(mapping.rule(account, account.code or '')[0], 1.0),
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
