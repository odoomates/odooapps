from odoo import fields, models


class OmKnowledgeTemplate(models.Model):
    _name = 'om.knowledge.template'
    _description = 'Knowledge Article Template'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    icon = fields.Char(help='An emoji shown before the title.')
    description = fields.Char(translate=True)
    body = fields.Html(sanitize_attributes=False)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    def action_use_template(self):
        """Create a private article from the template and open it."""
        self.ensure_one()
        article_id = self.env['om.knowledge.article'].create_article('private', template_id=self.id)
        return self.env['om.knowledge.article'].browse(article_id)._get_open_action()
