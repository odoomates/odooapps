import base64

from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import BinaryBytes, file_open

PIXEL = BinaryBytes(base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='))


@tagged('post_install', '-at_install')
class TestKnowledgeWebsite(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Article = cls.env['om.knowledge.article']
        cls.writer = new_test_user(cls.env, login='om_knowledge_web_writer', name='Wanda Writer')
        cls.other = new_test_user(cls.env, login='om_knowledge_web_other', name='Otto Other')
        cls.guide = cls.Article.create({
            'name': 'Published Guide',
            'internal_permission': 'write',
            'body': '<p>Guide text about zebrafish care.</p>',
            'is_published': True,
        })
        cls.draft = cls.Article.create({
            'name': 'Hidden Draft',
            'parent_id': cls.guide.id,
            'body': '<p>Secret flamingo plans.</p>',
        })
        cls.chapter = cls.Article.create({
            'name': 'Published Chapter',
            'parent_id': cls.guide.id,
            'body': '<p>Chapter text.</p>',
            'is_published': True,
        })

    def _get(self, url):
        self.authenticate(None, None)
        return self.url_open(url, allow_redirects=False)

    def test_published_article_is_public(self):
        response = self._get(self.guide.website_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('zebrafish', response.text)
        # its published sub-article is listed, the unpublished one is not
        self.assertIn('Published Chapter', response.text)
        self.assertNotIn('Hidden Draft', response.text)

    def test_unpublished_article_not_found(self):
        self.assertTrue(self.draft.website_url.startswith('/knowledge/'))
        response = self._get(self.draft.website_url)
        self.assertEqual(response.status_code, 404)
        self.assertNotIn('flamingo', response.text)

    def test_index_and_search(self):
        response = self._get('/knowledge')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Published Guide', response.text)
        self.assertNotIn('Hidden Draft', response.text)
        response = self._get('/knowledge?search=flamingo')
        self.assertNotIn('Hidden Draft', response.text)
        self.assertNotIn('flamingo plans', response.text)
        response = self._get('/knowledge?search=zebrafish')
        self.assertIn('Published Guide', response.text)

    def test_private_article_cannot_be_published(self):
        private = self.Article.with_user(self.writer).browse(
            self.Article.with_user(self.writer).create_article('private'))
        with self.assertRaises(ValidationError):
            private.is_published = True

    def test_article_made_private_is_hidden(self):
        article = self.Article.with_user(self.writer).create({
            'name': 'Was Public',
            'internal_permission': 'write',
            'body': '<p>Pelican notes.</p>',
            'member_ids': [Command.create({'user_id': self.writer.id, 'permission': 'write'})],
        })
        article.sudo().is_published = True
        url = article.website_url
        self.assertEqual(self._get(url).status_code, 200)
        # only its author keeps access: the article is private now, so the website hides it
        article.internal_permission = 'none'
        self.assertEqual(article.category, 'private')
        self.assertEqual(self._get(url).status_code, 404)
        self.assertNotIn('Was Public', self._get('/knowledge').text)
        self.assertNotIn('Was Public', self._get('/knowledge?search=pelican').text)

    def test_trashed_article_is_hidden(self):
        url = self.chapter.website_url
        self.chapter.action_archive()
        self.assertFalse(self.chapter.is_published)
        self.assertEqual(self._get(url).status_code, 404)

    def test_slug_redirect(self):
        response = self._get('/knowledge/wrong-name-%s' % self.guide.id)
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.headers['Location'].endswith(self.guide.website_url))
        self.assertEqual(self._get('/knowledge/wrong-name-%s' % self.draft.id).status_code, 404)
        self.assertEqual(self._get('/knowledge/not-an-article').status_code, 404)

    def test_links_to_unpublished_articles(self):
        self.guide.body = (
            '<p><a href="/odoo/knowledge/%s">chapter</a> <a href="/odoo/knowledge/%s">draft</a></p>'
            % (self.chapter.id, self.draft.id))
        text = self._get(self.guide.website_url).text
        self.assertIn('href="%s"' % self.chapter.website_url, text)
        self.assertNotIn('/odoo/knowledge/%s' % self.draft.id, text)

    def test_embedded_views_are_removed(self):
        self.guide.body = (
            '<p>Before</p><div data-embedded="omKnowledgeView" class="o_om_knowledge_embedded_view_host" '
            'data-embedded-props=\'{"resModel":"res.partner","viewType":"list","domain":"[]","title":"Customers"}\'>'
            '</div><p>After</p>')
        text = self._get(self.guide.website_url).text
        self.assertIn('After', text)
        self.assertNotIn('omKnowledgeView', text)
        self.assertNotIn('res.partner', text)

    def test_cover_image_access(self):
        self.guide.cover_image = PIXEL
        self.draft.cover_image = PIXEL
        url = '/web/image/om.knowledge.article/%s/cover_image'
        # without access, the image route answers the placeholder image
        with file_open('web/static/img/placeholder.png', 'rb') as placeholder_file:
            placeholder = placeholder_file.read()
        self.assertNotEqual(self._get(url % self.guide.id).content, placeholder)
        self.assertEqual(self._get(url % self.draft.id).content, placeholder)
        # a published article that becomes private no longer shares its fields
        self.guide.write({'internal_permission': 'none', 'member_ids': [
            Command.create({'user_id': self.writer.id, 'permission': 'write'})]})
        self.assertEqual(self.guide.category, 'private')
        self.assertEqual(self._get(url % self.guide.id).content, placeholder)

    def test_files_of_the_body_only(self):
        Attachment = self.env['ir.attachment']
        shown = Attachment.create({
            'name': 'shown.png', 'raw': PIXEL, 'res_model': 'om.knowledge.article', 'res_id': self.guide.id})
        chatter = Attachment.create({
            'name': 'chatter.png', 'raw': PIXEL, 'res_model': 'om.knowledge.article', 'res_id': self.guide.id})
        other = Attachment.create({
            'name': 'other.png', 'raw': PIXEL, 'res_model': 'om.knowledge.article', 'res_id': self.draft.id})
        self.guide.body = '<p><img src="/web/image/%s-abcdef12/shown.png"/> <img src="/web/image/%s"/></p>' % (
            shown.id, other.id)
        text = self._get(self.guide.website_url).text
        self.assertIn('/knowledge/file/%s/%s' % (self.guide.id, shown.id), text)
        self.assertEqual(self._get('/knowledge/file/%s/%s' % (self.guide.id, shown.id)).status_code, 200)
        # a file of the chatter, or of another article, is not served
        self.assertEqual(self._get('/knowledge/file/%s/%s' % (self.guide.id, chatter.id)).status_code, 404)
        self.assertEqual(self._get('/knowledge/file/%s/%s' % (self.guide.id, other.id)).status_code, 404)
        self.assertEqual(self._get('/knowledge/file/%s/%s' % (self.draft.id, other.id)).status_code, 404)

    def test_publish_rights(self):
        reader_article = self.Article.create({
            'name': 'Read Only',
            'internal_permission': 'read',
            'member_ids': [Command.create({'user_id': self.writer.id, 'permission': 'write'})],
        })
        with self.assertRaises(AccessError):
            reader_article.with_user(self.other).is_published = True
        reader_article.with_user(self.writer).is_published = True
        self.assertTrue(reader_article.is_published)

    def test_seo_meta(self):
        self.guide.write({'website_meta_title': 'Zebrafish Guide', 'website_meta_description': 'All about zebrafish.'})
        text = self._get(self.guide.website_url).text
        self.assertIn('<title>Zebrafish Guide', text)
        self.assertIn('All about zebrafish.', text)
        self.chapter.website_meta_description = False
        self.assertIn('name="description" content="Chapter text."', self._get(self.chapter.website_url).text)
