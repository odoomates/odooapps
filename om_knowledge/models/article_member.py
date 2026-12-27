from odoo import api, fields, models

MEMBER_PERMISSIONS = [
    ('write', 'Can edit'),
    ('read', 'Can read'),
]

# set by the articles that create their own members: their access rights are checked on the article.
# An object, so that a context sent by a client can never hold it.
MEMBERS_OF_ARTICLE = object()


class OmKnowledgeArticleMember(models.Model):
    _name = 'om.knowledge.article.member'
    _description = 'Knowledge Article Member'
    _order = 'id'

    article_id = fields.Many2one('om.knowledge.article', required=True, index=True, ondelete='cascade')
    user_id = fields.Many2one(
        'res.users', required=True, index=True, ondelete='cascade',
        domain=[('share', '=', False)])
    permission = fields.Selection(MEMBER_PERMISSIONS, default='write', required=True)

    _unique_member = models.Constraint(
        'unique(article_id, user_id)',
        'A person is a member of an article only once.',
    )

    # A member gives access to the article: the record rules alone, checked with the new member in place, would let
    # people add themselves to any article.

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('om_knowledge_members') is not MEMBERS_OF_ARTICLE:
            default_id = self.default_get(['article_id']).get('article_id')
            article_ids = {vals.get('article_id', default_id) for vals in vals_list} - {None, False}
            self.env['om.knowledge.article'].browse(article_ids).check_access('write')
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('article_id'):
            self.env['om.knowledge.article'].browse(vals['article_id']).check_access('write')
        return super().write(vals)

    @api.constrains('permission', 'user_id')
    def _check_article_has_editor(self):
        self.article_id._check_has_editor()
