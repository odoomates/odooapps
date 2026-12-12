from odoo import api, fields, models
from odoo.fields import Command


class OmL10nQaCitCategory(models.Model):
    """A kind of adjustment between the accounting profit and the taxable income of the Qatari corporate income
    tax: expenses that are not deductible, income that is exempt, or other adjustments.

    The accounts of a category are the accounts carrying its account tag, so a category reads its amount from the
    books; the donations category adds only the part above the limit of the return; a manual category is entered
    on the return.
    """
    _name = 'om.l10n.qa.cit.category'
    _description = 'Qatar Corporate Income Tax Adjustment Category'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection(
        [('add', 'Non-deductible expense (added)'), ('deduct', 'Exempt income (deducted)'),
         ('other', 'Other adjustment')], required=True, default='add')
    source = fields.Selection(
        [('tag', 'Accounts with the tag'), ('donations', 'Donations above the limit'),
         ('manual', 'Entered on the return')], required=True, default='tag')
    tag_id = fields.Many2one(
        'account.account.tag', string="Account Tag", domain="[('applicability', '=', 'accounts')]",
        help="The accounts carrying this tag make the amount of the category.")
    account_ids = fields.Many2many(
        'account.account', string="Accounts", compute='_compute_account_ids', inverse='_inverse_account_ids',
        help="The accounts of the current company carrying the tag of the category.")
    legal_reference = fields.Char()
    note = fields.Text(translate=True)

    @api.depends('tag_id')
    @api.depends_context('company')
    def _compute_account_ids(self):
        Account = self.env['account.account']
        for category in self:
            category.account_ids = Account.search([
                ('tag_ids', 'in', category.tag_id.ids), ('company_ids', 'in', self.env.company.id),
            ]) if category.tag_id else Account

    def _inverse_account_ids(self):
        Account = self.env['account.account']
        for category in self:
            if not category.tag_id:
                continue
            before = Account.search([('tag_ids', 'in', category.tag_id.ids),
                                     ('company_ids', 'in', self.env.company.id)])
            (before - category.account_ids).write({'tag_ids': [Command.unlink(category.tag_id.id)]})
            (category.account_ids - before).write({'tag_ids': [Command.link(category.tag_id.id)]})
