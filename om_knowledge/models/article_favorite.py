from odoo import fields, models


class OmKnowledgeFavorite(models.Model):
    _name = 'om.knowledge.favorite'
    _description = 'Favorite Knowledge Article'
    _order = 'sequence, id'

    article_id = fields.Many2one('om.knowledge.article', required=True, index=True, ondelete='cascade')
    user_id = fields.Many2one(
        'res.users', required=True, index=True, ondelete='cascade', default=lambda self: self.env.user)
    sequence = fields.Integer(default=10)

    _unique_favorite = models.Constraint(
        'unique(article_id, user_id)',
        'An article is a favorite of a user only once.',
    )
