from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import KnowledgeCommon


@tagged('post_install', '-at_install')
class TestRecordLinks(KnowledgeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Azure Interior Test'})

    def _articles_of_partner(self, user):
        result = self.Article.with_user(user).get_record_articles('res.partner', self.partner.id)
        return [article['id'] for article in result['articles']]

    def test_create_article_for_record(self):
        article_id = self.Article.with_user(self.user_a).create_article_for_record('res.partner', self.partner.id)
        article = self.Article.browse(article_id)
        self.assertEqual(article.name, 'Azure Interior Test')
        self.assertEqual(article.category, 'workspace')
        self.assertEqual(self._articles_of_partner(self.user_a), [article.id])
        self.assertEqual(self._articles_of_partner(self.user_b), [article.id])
        self.assertEqual(
            [(r['res_model'], r['res_id']) for r in article.with_user(self.user_b).linked_records],
            [('res.partner', self.partner.id)])

    def test_private_article_link_stays_private(self):
        private = self._create_private(self.user_a, name='My partner notes')
        private.with_user(self.user_a).link_record('res.partner', self.partner.id)
        self.assertEqual(self._articles_of_partner(self.user_a), [private.id])
        # another user sees neither the article nor the link
        self.assertEqual(self._articles_of_partner(self.user_b), [])
        self.assertFalse(self.env['om.knowledge.article.link'].with_user(self.user_b).search(
            [('res_model', '=', 'res.partner'), ('res_id', '=', self.partner.id)]))
        with self.assertRaises(AccessError):
            private.with_user(self.user_b).link_record('res.partner', self.partner.id)

    def test_link_once_and_unlink(self):
        article = self._create_workspace(self.user_a, permission='read')
        article.with_user(self.user_a).link_record('res.partner', self.partner.id)
        article.with_user(self.user_a).link_record('res.partner', self.partner.id)
        self.assertEqual(len(article.record_link_ids), 1)
        # a reader may not remove the link of an editor...
        with self.assertRaises(AccessError):
            article.record_link_ids.with_user(self.user_b).unlink()
        # ...but may link the article to another record, and remove that link
        other = self.env['res.partner'].create({'name': 'Deco Addict Test'})
        link = self.env['om.knowledge.article.link'].browse(
            article.with_user(self.user_b).link_record('res.partner', other.id))
        link.with_user(self.user_b).unlink()
        self.assertFalse(link.exists())
        self.assertEqual(len(article.record_link_ids), 1)

    def test_record_access_is_checked(self):
        article = self._create_workspace(self.user_a)
        with self.assertRaises(UserError):
            article.with_user(self.user_a).link_record('res.partner', 0)
        with self.assertRaises(UserError):
            article.with_user(self.user_a).link_record('not.a.model', self.partner.id)
        # a record the user cannot read cannot be linked, nor its articles listed
        parameter = self.env['ir.config_parameter'].search([], limit=1)
        with self.assertRaises(AccessError):
            article.with_user(self.user_a).link_record('ir.config_parameter', parameter.id)
        with self.assertRaises(AccessError):
            self.Article.with_user(self.user_a).get_record_articles('ir.config_parameter', parameter.id)

    def test_trashed_and_deleted_records(self):
        article = self._create_workspace(self.user_a)
        article.with_user(self.user_a).link_record('res.partner', self.partner.id)
        article.with_user(self.user_a).action_archive()
        self.assertEqual(self._articles_of_partner(self.user_a), [])
        article.with_user(self.user_a).action_unarchive()
        self.assertEqual(self._articles_of_partner(self.user_a), [article.id])
        # a deleted record no longer shows on the article
        self.partner.unlink()
        article.invalidate_recordset()
        self.assertFalse(article.with_user(self.user_a).linked_records)

    def test_embedded_view_info(self):
        info = self.Article.with_user(self.user_b).get_embedded_view_info('res.partner')
        self.assertTrue(info['allowed'])
        self.assertTrue(info['name'])
        # models the user may not read, technical models and unknown ones are refused
        for model in ('ir.config_parameter', 'res.users.apikeys', 'om.knowledge.article.member', 'not.a.model'):
            self.assertEqual(
                self.Article.with_user(self.user_b).get_embedded_view_info(model), {'allowed': False, 'name': ''})
