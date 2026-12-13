from odoo import http
from odoo.fields import Domain
from odoo.http import request

SEARCH_LIMIT = 40


def sitemap_articles(env, rule, qs):
    Article = env['om.knowledge.article']
    for article in Article.sudo().search(Article._website_domain(env.website), order='id'):
        loc = article.website_url
        if not qs or qs.lower() in loc.lower():
            yield {'loc': loc, 'lastmod': article.write_date.date()}


class KnowledgeWebsite(http.Controller):

    @http.route('/knowledge', type='http', auth='public', website=True, sitemap=True, readonly=True)
    def knowledge_index(self, search='', **kwargs):
        Article = request.env['om.knowledge.article']
        website = request.env.website
        results = []
        if search:
            results = Article.sudo()._search_with_snippets(
                search, domain=Article._website_domain(website), limit=SEARCH_LIMIT)
        return request.render('om_knowledge_website.knowledge_index', {
            'roots': Article._website_roots(website),
            'search': search,
            'results': results,
        })

    @http.route('/knowledge/<string:slug>', type='http', auth='public', website=True,
                sitemap=sitemap_articles, readonly=True)
    def knowledge_article(self, slug, **kwargs):
        article = self._get_visible_article(slug)
        if not article:
            raise request.not_found()
        if request.env['ir.http']._slug(article) != slug:
            return request.redirect(article.website_url, code=301)
        website = request.env.website
        ancestors = article._website_ancestors(website)
        top = ancestors[:1] or article
        return request.render('om_knowledge_website.knowledge_article', {
            'article': article,
            'main_object': article,
            'ancestors': ancestors,
            'children': article._website_children(website),
            'top': top,
            'body': article._website_body(website),
        })

    @http.route('/knowledge/file/<int:article_id>/<int:attachment_id>', type='http', auth='public',
                website=True, sitemap=False, readonly=True)
    def knowledge_file(self, article_id, attachment_id, **kwargs):
        """The files that the body of a visible article shows, and only them."""
        article = request.env['om.knowledge.article'].browse(article_id)._website_visible(request.env.website)
        if not article or attachment_id not in article._website_file_ids():
            raise request.not_found()
        attachment = request.env['ir.attachment'].sudo().search(Domain.AND([
            Domain('id', '=', attachment_id),
            Domain('res_model', '=', 'om.knowledge.article'),
            Domain('res_id', '=', article.id),
        ]))
        if not attachment:
            raise request.not_found()
        return request.env['ir.binary']._get_stream_from(attachment).get_response()

    def _get_visible_article(self, slug):
        __, article_id = request.env['ir.http']._unslug(slug)
        if not article_id:
            return request.env['om.knowledge.article']
        return request.env['om.knowledge.article'].browse(article_id)._website_visible(request.env.website)
