from odoo import api, fields, models
from odoo.tools import sql

TEXT_FIELDS = {'name', 'body'}
ACCESS_FIELDS = {'active', 'parent_id', 'inherit_access', 'internal_permission', 'member_ids', 'om_ai_hidden'}


class OmKnowledgeArticle(models.Model):
    _inherit = 'om.knowledge.article'

    om_ai_hidden = fields.Boolean(
        string='Not for the AI',
        help='No AI reads this article and its sub-articles, whoever asks: not their text, title, comments, files '
             'and messages.')
    om_ai_excluded = fields.Boolean(
        string='Kept Away from the AI', compute='_compute_om_ai_excluded', store=True, recursive=True,
        help='The article, or an article above it, is not for the AI.')

    def _auto_init(self):
        # at the installation no article is kept away: the empty column says so. Computing it
        # would give all the articles a new date of change and a new last editor.
        if not sql.column_exists(self.env.cr, self._table, 'om_ai_excluded'):
            sql.create_column(self.env.cr, self._table, 'om_ai_excluded', 'bool')
        return super()._auto_init()

    @api.depends('om_ai_hidden', 'parent_id.om_ai_excluded')
    def _compute_om_ai_excluded(self):
        for article in self:
            article.om_ai_excluded = article.om_ai_hidden or article.parent_id.om_ai_excluded

    @api.model_create_multi
    def create(self, vals_list):
        articles = super().create(vals_list)
        self.env['om.ai.knowledge.passage']._trigger_update()
        return articles

    def write(self, vals):
        res = super().write(vals)
        if ACCESS_FIELDS & set(vals):
            self._om_ai_access_changed()
        elif TEXT_FIELDS & set(vals):
            # nothing is read or sent while the user saves
            self.env['om.ai.knowledge.passage']._trigger_update()
        return res

    @api.model
    def _om_ai_access_changed(self):
        """What became private or was kept away leaves the search at once, the
        sub-articles included."""
        Passage = self.env['om.ai.knowledge.passage']
        Passage._remove_closed()
        Passage._trigger_update()

    def _om_ai_index(self):
        for article in self:
            self.env['om.ai.knowledge.passage']._replace(article)
