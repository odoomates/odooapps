from odoo import api, models

from odoo.addons.om_knowledge.models.article_member import MEMBERS_OF_ARTICLE


class OmKnowledgeArticleMember(models.Model):
    _inherit = 'om.knowledge.article.member'

    # an article becomes private or shared with its members

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('om_knowledge_members') is MEMBERS_OF_ARTICLE:
            # the article takes care of it, once it has all its members
            return super().create(vals_list)
        default_id = self.default_get(['article_id']).get('article_id')
        articles = self.env['om.knowledge.article'].browse(
            {vals.get('article_id', default_id) for vals in vals_list} - {None, False})
        state = articles._website_state()
        members = super().create(vals_list)
        articles._leave_website(*state)
        return members

    def write(self, vals):
        articles = self.sudo().article_id | self.env['om.knowledge.article'].sudo().browse(vals.get('article_id') or [])
        state = articles._website_state()
        res = super().write(vals)
        articles._leave_website(*state)
        return res

    def unlink(self):
        if self.env.context.get('om_knowledge_members') is MEMBERS_OF_ARTICLE:
            # the same: the article may get other members at the same time
            return super().unlink()
        articles = self.sudo().article_id
        state = articles._website_state()
        res = super().unlink()
        articles._leave_website(*state)
        return res
