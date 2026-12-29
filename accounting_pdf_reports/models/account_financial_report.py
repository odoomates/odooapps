from odoo import _, api, models, fields
from odoo.exceptions import ValidationError


class AccountFinancialReport(models.Model):
    _name = "account.financial.report"
    _description = "Account Report"

    @api.depends('parent_id', 'parent_id.level')
    def _get_level(self):
        '''Returns a dictionary with key=the ID of a record and value = the level of this
           record in the tree structure.'''
        for report in self:
            level = 0
            if report.parent_id:
                level = report.parent_id.level + 1
            report.level = level

    def _get_children_by_order(self):
        res = self
        # the id after the sequence: the sections without one keep the order they were created in
        children = self.search([('parent_id', 'in', self.ids)], order='sequence ASC, id ASC')
        if children:
            for child in children:
                res += child._get_children_by_order()
        return res

    name = fields.Char('Report Name', required=True, translate=True)
    parent_id = fields.Many2one('account.financial.report', 'Parent')
    children_ids = fields.One2many('account.financial.report', 'parent_id', 'Account Report')
    sequence = fields.Integer('Sequence')
    level = fields.Integer(compute='_get_level', string='Level', store=True, recursive=True)
    type = fields.Selection([
        ('sum', 'View'),
        ('accounts', 'Accounts'),
        ('account_type', 'Account Type'),
        ('account_report', 'Report Value'),
        ('earnings', 'Unallocated Earnings'),
        ], 'Type', default='sum')
    earnings_period = fields.Selection([
        ('previous', 'Previous Fiscal Years'),
        ('current', 'Current Fiscal Year'),
        ], 'Fiscal Years',
        help="The earnings not allocated yet to the reserves, of the fiscal years before the one of the date of "
             "the report, or of that fiscal year up to the date: the balance of the income, the expense and the "
             "unaffected earnings account, which start again at zero every fiscal year.")
    account_ids = fields.Many2many(
        'account.account', 'account_account_financial_report',
        'report_line_id', 'account_id', 'Accounts', context={'active_test': False}
    )
    account_report_id = fields.Many2one('account.financial.report', 'Report Value')
    # TODO in 21.0: replace by a domain on account.account, with a migration of the sections, and remove
    # account.account.type
    account_type_ids = fields.Many2many(
        'account.account.type', 'account_account_financial_report_type',
        'report_id', 'account_type_id', 'Account Types'
    )
    report_domain = fields.Char(string="Report Domain")
    sign = fields.Selection(
        [('-1', 'Reverse balance sign'), ('1', 'Preserve balance sign')], 'Sign on Reports',
        required=True, default='1',
        help='For accounts that are typically more debited than credited and that you would '
             'like to print as negative amounts in your reports, you should reverse the sign '
             'of the balance; e.g.: Expense account. The same applies for accounts that are '
             'typically more credited than debited and that you would like to print as positive '
             'amounts in your reports; e.g.: Income account.'
    )
    display_detail = fields.Selection([
        ('no_detail', 'No detail'),
        ('detail_flat', 'Display children flat'),
        ('detail_with_hierarchy', 'Display children with hierarchy')
        ], 'Display details', default='detail_flat')
    style_overwrite = fields.Selection([
        ('0', 'Automatic formatting'),
        ('1', 'Main Title 1 (bold, underlined)'),
        ('2', 'Title 2 (bold)'),
        ('3', 'Title 3 (bold, smaller)'),
        ('4', 'Normal Text'),
        ('5', 'Italic Text (smaller)'),
        ('6', 'Smallest Text'),
        ], 'Financial Report Style', default='0',
        help="You can set up here the format you want this record to be displayed. "
             "If you leave the automatic formatting, it will be computed based on the "
             "financial reports hierarchy (auto-computed field 'level').")
    children_ids = fields.One2many('account.financial.report', 'parent_id', string='Children')
    check_missing_accounts = fields.Boolean(
        string='Check for Missing Accounts',
        help="Tell the accountants, on screen only, when accounts with a balance are in no section of this report. "
             "For a report of income and expenses, only the income and expense accounts are checked.")

    @api.constrains('parent_id')
    def _check_parent_id(self):
        if self._has_cycle():
            raise ValidationError(_('A section of a financial report cannot be placed under itself or under one of its sub-sections.'))

    def _get_amount_sources(self):
        """ The sections the amount of this one is computed from """
        self.ensure_one()
        if self.type == 'sum':
            return self.children_ids
        if self.type == 'account_report':
            return self.account_report_id
        return self.browse()

    def _get_missing_accounts(self, accounts):
        """ :return: the accounts, among the ones given, that this report should count and that none of the sections
        its amount comes from does """
        self.ensure_one()
        sections = todo = self
        while todo:
            todo = todo[0]._get_amount_sources() - sections | todo[1:]
            sections |= todo
        listed = sections.filtered(lambda section: section.type == 'accounts').account_ids
        types = set(sections.filtered(lambda section: section.type == 'account_type').account_type_ids.mapped('type'))
        with_earnings = 'earnings' in sections.mapped('type')
        # a report of income and expenses only, as the Profit and Loss, leaves the other accounts out on purpose
        with_balances = (
            with_earnings
            or any(not account_type.startswith(('income', 'expense')) for account_type in types)
            or any(account.internal_group not in ('income', 'expense') for account in listed))
        return accounts.filtered(lambda account: (
            account.account_type != 'off_balance'
            and (with_balances or account.internal_group in ('income', 'expense'))
            and account not in listed
            and account.account_type not in types
            and not (with_earnings and not account.include_initial_balance)))

    def _shows_missing_accounts(self):
        """ Whether the user is told about the accounts missing in this report: the accountants, who can tell where
        they belong """
        return bool(self.check_missing_accounts) and (
            self.env.user.has_group('account.group_account_user')
            or self.env.user.has_group('account.group_account_manager'))

    def _get_missing_accounts_notice(self, balances):
        """ :param balances: {account id: balance} of the period of the report
        :return: the message about the accounts with a balance that this report leaves out, or an empty string """
        currency = self.env.company.currency_id
        accounts = self.env['account.account'].with_context(active_test=False).browse(
            [account_id for account_id, balance in balances.items() if not currency.is_zero(balance)])
        missing = self._get_missing_accounts(accounts).sorted(lambda account: (account.code or '', account.id))
        if not missing:
            return ''
        names = ', '.join(' '.join(filter(None, [account.code, account.name])) for account in missing[:5])
        if len(missing) > 5:
            names = self.env._('%(accounts)s and %(count)s more', accounts=names, count=len(missing) - 5)
        return self.env._(
            'Accounts with a balance are in no section of this report, its totals do not include them: '
            '%(accounts)s. Add them to a section in the Financial Reports of the configuration.', accounts=names)

    @api.constrains('type', 'account_report_id', 'parent_id')
    def _check_amount_sources(self):
        # the report computes the amount of a View from its children and the amount of a Report Value
        # from the section it names: a section whose amount comes back to itself would never end
        for report in self:
            seen = set()
            todo = report._get_amount_sources()
            while todo:
                section = todo[0]
                todo = todo[1:]
                if section == report:
                    raise ValidationError(_(
                        'The amount of the section "%s" depends on itself: a Report Value cannot name the '
                        'section itself, nor a section that sums it.', report.name))
                if section.id not in seen:
                    seen.add(section.id)
                    todo |= section._get_amount_sources()

    menu_id = fields.Many2one('ir.ui.menu', string="Menu", readonly=True, copy=False, ondelete='set null',
                              help="The menu that opens this report.")
    menu_action_id = fields.Many2one('ir.actions.server', string="Menu Action", readonly=True, copy=False,
                                     ondelete='set null')

    def action_open_report(self):
        """ What the menu of the report opens: the report wizard with this report chosen. """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'accounting.report',
            'view_mode': 'form',
            'views': [(self.env.ref('accounting_pdf_reports.accounting_report_view').id, 'form')],
            'target': 'new',
            'context': {'default_account_report_id': self.id},
        }

    def action_create_menu(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Add to Menu"),
            'res_model': 'account.financial.report.menu',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_report_id': self.id},
        }

    def action_remove_menu(self):
        self._remove_menu()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _remove_menu(self):
        menus = self.sudo().menu_id
        actions = self.sudo().menu_action_id
        self.sudo().write({'menu_id': False, 'menu_action_id': False})
        menus.unlink()
        actions.unlink()

    def unlink(self):
        self._remove_menu()
        return super().unlink()
