import re

from markupsafe import Markup

from odoo import api, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools.mail import html_to_inner_content

# links to an article in the backend, as the editor inserts them
ARTICLE_LINK_RE = re.compile(r'href="(?:https?://[^/"]+)?/odoo/knowledge/(\d+)"')
# files of the article: uploaded images and documents
FILE_LINK_RE = re.compile(r'(src|href)="/web/(?:image|content)/(\d+)(?:-[0-9a-fA-F]+)?(?:/[^"?]*)?(?:\?[^"]*)?"')
# live views of records: they show internal data, never on the website
EMBEDDED_VIEW_RE = re.compile(r'<div[^>]*data-embedded="omKnowledgeView"[^>]*>.*?</div>', re.DOTALL)
META_DESCRIPTION_SIZE = 160


class OmKnowledgeArticle(models.Model):
    _name = 'om.knowledge.article'
    _inherit = ['om.knowledge.article', 'website.seo.metadata', 'website.published.multi.mixin']

    @api.constrains('is_published')
    def _check_published_not_private(self):
        for article in self:
            if article.is_published and article.category == 'private':
                raise ValidationError(self.env._(
                    'The private article "%s" cannot be published: share it with the workspace first.',
                    article.display_name))

    def _compute_website_url(self):
        super()._compute_website_url()
        for article in self:
            if article.id:
                article.website_url = '/knowledge/%s' % self.env['ir.http']._slug(article)

    @api.model
    def _website_domain(self, website=None):
        """The articles anybody may read on ``website``: published, not in the trash and not private."""
        website = website or self.env.website
        return Domain.AND([
            Domain('is_published', '=', True),
            Domain('active', '=', True),
            Domain('category', '!=', 'private'),
            Domain(website.website_domain()),
        ])

    def _website_visible(self, website=None):
        """The articles of ``self`` that are visible on ``website``, as superuser."""
        return self.sudo().exists().filtered_domain(self._website_domain(website))

    def _can_return_content(self, field_name=None, access_token=None):
        # the website lets anybody download the fields of a published record: only when it is visible
        self.ensure_one()
        if not self._website_visible():
            return False
        return super()._can_return_content(field_name, access_token)

    # ------------------------------------------------------------
    # Website pages
    # ------------------------------------------------------------

    def _website_ancestors(self, website=None):
        """The visible ancestors of the article, from the top, up to the first one that is not visible."""
        self.ensure_one()
        ancestors = self.browse()
        parent = self.parent_id
        while parent and parent._website_visible(website):
            ancestors = parent + ancestors
            parent = parent.parent_id
        return ancestors.sudo()

    def _website_children(self, website=None):
        self.ensure_one()
        return self.sudo().search(
            Domain('parent_id', '=', self.id) & self._website_domain(website), order='sequence, id')

    @api.model
    def _website_roots(self, website=None):
        """The visible articles whose parent is not visible: the entries of the help center."""
        articles = self.sudo().search(self._website_domain(website), order='sequence, id')
        return articles.filtered(lambda article: article.parent_id not in articles)

    def _website_body(self, website=None):
        """The body for the public page: links to visible articles lead to their page, and files are served
        through the article."""
        self.ensure_one()
        body = EMBEDDED_VIEW_RE.sub('', str(self.body or ''))

        def article_link(match):
            article = self.browse(int(match.group(1))).exists()
            if article and article._website_visible(website):
                return 'href="%s"' % article.sudo().website_url
            return 'href="#"'

        def file_link(match):
            return '%s="/knowledge/file/%s/%s"' % (match.group(1), self.id, match.group(2))

        # the body is sanitized html: only the urls of its links change
        return Markup(FILE_LINK_RE.sub(file_link, ARTICLE_LINK_RE.sub(article_link, body)))  # noqa: S704

    def _website_file_ids(self):
        """The ids of the attachments the body shows."""
        self.ensure_one()
        return {int(match.group(2)) for match in FILE_LINK_RE.finditer(self.body or '')}

    def _website_description(self):
        self.ensure_one()
        text = re.sub(r'\s+', ' ', html_to_inner_content(self.body or '')).strip()
        if len(text) > META_DESCRIPTION_SIZE:
            text = text[:META_DESCRIPTION_SIZE].rsplit(' ', 1)[0] + '...'
        return text

    def _default_website_meta(self):
        meta = super()._default_website_meta()
        description = self._website_description()
        if description:
            meta['default_meta_description'] = description
            meta['default_opengraph']['og:description'] = description
        if self.cover_image:
            meta['default_opengraph']['og:image'] = '/web/image/om.knowledge.article/%s/cover_image' % self.id
        return meta
