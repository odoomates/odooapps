from odoo import api, fields, models
from odoo.fields import Command


class OmL10nAeCtCategory(models.Model):
    """A kind of adjustment between the accounting income and the taxable income of the UAE corporate tax return:
    expenses that are not deductible (in full or in part), income that is exempt, or other adjustments.

    The accounts of a category are the accounts carrying its account tag (core account tags), so a category reads
    its amount from the books; the income tax category reads the income tax expense of the statements; a manual
    category is entered on the return.
    """
    _name = 'om.l10n.ae.ct.category'
    _description = 'UAE Corporate Tax Adjustment Category'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection(
        [('add', 'Non-deductible expense (added)'), ('deduct', 'Exempt income (deducted)'),
         ('other', 'Other adjustment')], required=True, default='add')
    source = fields.Selection(
        [('tag', 'Accounts with the tag'), ('income_tax', 'Income tax expense of the statements'),
         ('manual', 'Entered on the return')], required=True, default='tag')
    percent = fields.Float(
        string="Share (%)", default=100.0, digits=(16, 2),
        help="The share of the balance of the accounts that is adjusted: 50 for client entertainment, of which "
             "half is deductible.")
    election = fields.Selection(
        [('realisation', 'Realisation basis'), ('foreign_pe', 'Foreign permanent establishment exemption')],
        help="The category applies only when the return makes this election.")
    tag_id = fields.Many2one(
        'account.account.tag', string="Account Tag", domain="[('applicability', '=', 'accounts')]",
        help="The accounts carrying this tag make the amount of the category.")
    account_ids = fields.Many2many(
        'account.account', string="Accounts", compute='_compute_account_ids', inverse='_inverse_account_ids',
        help="The accounts of the current company carrying the tag of the category.")
    legal_reference = fields.Char(string="Legal Reference")
    note = fields.Text(string="Note", translate=True)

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
