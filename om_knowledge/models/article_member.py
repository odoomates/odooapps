from odoo import api, fields, models

MEMBER_PERMISSIONS = [
    ('write', 'Can edit'),
    ('read', 'Can read'),
]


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

    @api.constrains('permission', 'user_id')
    def _check_article_has_editor(self):
        self.article_id._check_has_editor()
