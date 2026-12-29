import json
import re
from html import escape as html_escape

from lxml import etree
from lxml import html as lxml_html

from odoo import SUPERUSER_ID, api, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools.mail import html_sanitize, html_to_inner_content

# links to an article in the backend, as the editor inserts them
ARTICLE_LINK_RE = re.compile(r'^(?:https?://[^/"]+)?/odoo/knowledge/(\d+)/?$')
# files of the article: uploaded images and documents
FILE_LINK_RE = re.compile(r'^/web/(?:image|content)/(\d+)(?:-[0-9a-fA-F]+)?(?:/[^?]*)?(?:\?.*)?$')
# the key that opens a file without access rights
ACCESS_TOKEN_RE = re.compile(r'[?&]access_token=[^&"\'\s)]*')
# what changes who sees an article on the website
VISIBILITY_FIELDS = {
    'active', 'is_published', 'website_published', 'website_id',
    'parent_id', 'inherit_access', 'internal_permission', 'member_ids',
}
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

    def write(self, vals):
        if not VISIBILITY_FIELDS & vals.keys():
            return super().write(vals)
        if vals.get('active') is False:
            vals = dict(vals, is_published=False)
        listed, private = self._website_state()
        res = super().write(vals)
        if {'is_published', 'website_published'} & vals.keys():
            private -= self
        self._leave_website(listed, private)
        if 'website_id' in vals:
            self._drop_cached_sitemaps()
        return res

    def _website_state(self):
        """Before a change of access: the published articles among these ones and their sub-articles, which may take
        their access from them, and the private ones still marked as published."""
        listed = self.sudo().with_context(active_test=False).search(
            [('id', 'child_of', self.ids), ('is_published', '=', True)])
        return listed, listed.filtered(lambda article: article.category == 'private')

    @api.model
    def _leave_website(self, listed, private):
        """After a change of access: what is private, or was until now, is not published anymore. Sharing an article
        does not put it back on the website."""
        listed = listed.exists()
        private = (private & listed) | listed.filtered(lambda article: article.category == 'private')
        private.filtered('is_published').is_published = False
        if not all(listed.mapped('is_published')):
            self._drop_cached_sitemaps()

    @api.model
    def _drop_cached_sitemaps(self):
        """The website keeps its sitemap for hours: build it again without the articles that left it."""
        self.env['ir.attachment'].sudo().search(
            [('type', '=', 'binary'), ('url', '=like', '/sitemap-%.xml')]).unlink()

    def _compute_website_url(self):
        for article in self:
            article.website_url = article.id and '/knowledge/%s' % article._website_slug() or '#'

    def _website_slug(self):
        """The name of the article in its address, the same for every visitor."""
        return self.env['ir.http']._slug(self.with_user(SUPERUSER_ID))

    @api.model
    def _website_domain(self, website=None):
        """The articles anybody may read on ``website``: published, not in the trash and not private."""
        website = website or self.env['website'].get_current_website()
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
        """The body for the public page: links to visible articles lead to their page, files are served through
        the article, and the live views of records, which show internal data, are left out."""
        self.ensure_one()
        root = self._parse_body()
        for element in root.xpath('//*[@data-embedded="omKnowledgeView"]'):
            element.drop_tree()
        for element in root.xpath('//*[@data-embedded="file"]'):
            file_id, name = self._embedded_file(element)
            link = lxml_html.Element('a', {'href': '/knowledge/file/%s/%s' % (self.id, file_id)})
            link.text = name
            link.tail = element.tail
            element.getparent().replace(element, link)
        for element in root.iter(etree.Element):
            for attribute in ('src', 'href'):
                url = element.get(attribute)
                if not url:
                    continue
                if attribute == 'href' and (match := ARTICLE_LINK_RE.match(url)):
                    article = self.browse(int(match.group(1)))._website_visible(website)
                    element.set('href', article.website_url if article else '#')
                elif match := FILE_LINK_RE.match(url):
                    element.set(attribute, '/knowledge/file/%s/%s' % (self.id, match.group(1)))
            for attribute, value in element.items():
                if 'access_token' in value:
                    element.set(attribute, ACCESS_TOKEN_RE.sub('', value))
        # without the element that holds the body
        body = html_escape(root.text or '') + ''.join(lxml_html.tostring(child, encoding='unicode') for child in root)
        return html_sanitize(body, sanitize_attributes=False)

    def _parse_body(self):
        return lxml_html.fragment_fromstring(str(self.body or ''), create_parent='div')

    @api.model
    def _embedded_file(self, element):
        """The id and the name of the file of a file block of the editor."""
        try:
            data = json.loads(element.get('data-embedded-props') or '{}')['fileData']
            return int(data['id']), data.get('name') or data.get('filename') or ''
        except (KeyError, TypeError, ValueError):
            return 0, ''

    def _website_file_ids(self):
        """The ids of the attachments the body shows."""
        self.ensure_one()
        root = self._parse_body()
        urls = root.xpath('//@src | //@href')
        file_ids = {int(match.group(1)) for match in map(FILE_LINK_RE.match, urls) if match}
        file_ids.update(self._embedded_file(element)[0] for element in root.xpath('//*[@data-embedded="file"]'))
        return file_ids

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
