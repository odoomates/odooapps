from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command


class OmMrpChangeApprover(models.Model):
    """ Who has to agree. Every rule that fits the product of a change asks one of its users. """
    _name = 'om.mrp.change.approver'
    _description = "Change Approver"
    _order = 'sequence, id'

    name = fields.Char(string="Approval", required=True, translate=True, help="For example Production or Quality.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    user_ids = fields.Many2many(
        'res.users', string="Approvers", required=True, domain="[('share', '=', False)]",
        help="One of them has to agree.")
    categ_ids = fields.Many2many(
        'product.category', string="Product Categories",
        help="Only for the products of these categories and the ones below them. Empty: every product.")
    company_id = fields.Many2one('res.company')
    not_by_author = fields.Boolean(
        string="Not by Who Prepared It", default=True,
        help="Who edited or submitted the change cannot give this approval.")

    @api.constrains('user_ids')
    def _check_user_ids(self):
        if any(not approver.user_ids for approver in self):
            raise ValidationError(self.env._("An approval needs at least one approver."))
        for user in self.user_ids:
            if not user.has_group('mrp.group_mrp_user'):
                raise ValidationError(self.env._("%s needs access to Manufacturing to approve changes.", user.name))

    def _prepare_approvals(self, change):
        """ :return: the values of the approvals asked for `change` """
        company = change.company_id
        rules = self.sudo().search([('company_id', 'in', [False, company.id] if company else [False])])
        parents = {int(categ) for categ in (change.product_tmpl_id.categ_id.parent_path or '').split('/') if categ}
        rules = rules.filtered(lambda rule: not rule.categ_ids or parents & set(rule.categ_ids.ids))
        if rules:
            return [{
                'name': rule.name,
                'user_ids': [Command.set(rule.user_ids.filtered(
                    lambda user: not company or company in user.company_ids).ids)],
                'not_by_author': rule.not_by_author,
            } for rule in rules]
        # nobody set up: an administrator of the engineering changes decides
        managers = self.env.ref('om_mrp_plm.group_plm_manager').sudo().all_user_ids.filtered(
            lambda user: user.active and not user.share and (not company or company in user.company_ids))
        return [{'name': self.env._("Engineering"), 'user_ids': [Command.set(managers.ids)]}]


class OmMrpChangeApproval(models.Model):
    """ Written by the buttons of the change only: no access right allows more than reading. """
    _name = 'om.mrp.change.approval'
    _description = "Change Approval"
    _order = 'id'

    change_id = fields.Many2one('om.mrp.change', required=True, index=True, ondelete='cascade')
    name = fields.Char(string="Approval", required=True)
    user_ids = fields.Many2many('res.users', string="Approvers")
    not_by_author = fields.Boolean(string="Not by Who Prepared It")
    state = fields.Selection([
        ('pending', "To Approve"),
        ('agreed', "Agreed"),
    ], string="Status", default='pending', required=True)
    user_id = fields.Many2one('res.users', string="Agreed By")
    date = fields.Datetime(string="Agreed On")

    def _get_possible_users(self):
        """ :return: who can give one of the approvals """
        users = self.env['res.users']
        for approval in self:
            users |= approval.user_ids.filtered('active') - (
                approval.change_id.contributor_ids if approval.not_by_author else users.browse())
        return users
