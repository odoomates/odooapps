from odoo import api, models


class OmKnowledgeArticleMember(models.Model):
    _inherit = 'om.knowledge.article.member'

    # an article becomes private or shared with its members

    @api.model_create_multi
    def create(self, vals_list):
        members = super().create(vals_list)
        members.article_id._om_ai_access_changed()
        return members

    def write(self, vals):
        res = super().write(vals)
        self.article_id._om_ai_access_changed()
        return res

    def unlink(self):
        res = super().unlink()
        self.env['om.knowledge.article']._om_ai_access_changed()
        return res
