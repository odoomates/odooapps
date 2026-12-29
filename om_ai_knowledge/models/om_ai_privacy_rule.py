from odoo import api, models

from .om_ai_knowledge_passage import ARTICLE

# What no AI sees, on top of the access of the user: the articles kept away from
# it and the private ones, but the user's own when they want them used.
OPEN_ARTICLE = (
    "('om_ai_excluded', '=', False), '|', ('category', 'in', ['workspace', 'shared']), "
    "'&', ('category', '=', 'private'), "
    "('eff_write_user_ids', 'in', user.ids if user.om_ai_private_articles else [])")
ARTICLE_RULES = {
    ARTICLE: '[%s]' % OPEN_ARTICLE,
    # what tells something of an article stays away with it
    **dict.fromkeys((
        'om.knowledge.article.link', 'om.knowledge.article.member', 'om.knowledge.favorite', 'om.knowledge.comment',
        'om.knowledge.comment.message',
    ), "[('article_id', 'any', [%s])]" % OPEN_ARTICLE),
}


class OmAiPrivacyRule(models.Model):
    _inherit = 'om.ai.privacy.rule'

    @api.model
    def _rules_data(self):
        """The rules of the administrator, and the record filters of the
        articles: every tool, link, file and message follows them."""
        if self.env.context.get('om_ai_only_admin_rules'):
            return super()._rules_data()
        return self._rules_data_with_articles()

    @api.model
    @api.ormcache()
    def _rules_data_with_articles(self):
        # cached: the rules worked out from this object are kept as long as it is the same one
        result = dict(self.with_context(om_ai_only_admin_rules=True)._rules_data())
        for model_name, domain in ARTICLE_RULES.items():
            rule = result.get(model_name) or {'hidden': frozenset(), 'masked': frozenset(), 'domains': ()}
            if not rule.get('blocked'):
                result[model_name] = dict(rule, domains=(*rule['domains'], domain))
        return result

    @api.model_create_multi
    def create(self, vals_list):
        rules = super().create(vals_list)
        rules._om_ai_update_articles()
        return rules

    def write(self, vals):
        res = super().write(vals)
        self._om_ai_update_articles()
        return res

    def _om_ai_update_articles(self):
        """A rule on the articles decides what may be sent to the embeddings model."""
        if any(rule.model == ARTICLE for rule in self):
            self.env['om.ai.knowledge.passage']._trigger_update()

    @api.ondelete(at_uninstall=False)
    def _unlink_update_articles(self):
        self._om_ai_update_articles()
