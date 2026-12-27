from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .common import KnowledgeCommon


@tagged('post_install', '-at_install')
class TestKnowledgeAccess(KnowledgeCommon):

    def test_private_article(self):
        private = self._create_private(self.user_a, name='Diary')
        self.assertEqual(private.category, 'private')
        self.assertEqual(private.eff_internal_permission, 'none')
        self.assertEqual(private.eff_write_user_ids, self.user_a)
        # the owner reads and edits it
        private.with_user(self.user_a).write({'body': '<p>My secret</p>'})
        # nobody else, not even the knowledge administrator, reaches it
        for user in (self.user_b, self.manager):
            Article = self.Article.with_user(user)
            self.assertFalse(Article.search([('id', '=', private.id)]))
            with self.assertRaises(AccessError):
                Article.browse(private.id).read(['name'])
            with self.assertRaises(AccessError):
                Article.browse(private.id).write({'name': 'Hacked'})
            self.assertNotIn(private.id, [a['id'] for a in Article.get_tree()['articles']])
            self.assertFalse(Article.search_articles('secret'))
            self.assertFalse(self.env['om.knowledge.article.member'].with_user(user).search(
                [('article_id', '=', private.id)]))

    def test_private_child_stays_private(self):
        private = self._create_private(self.user_a)
        child_id = self.Article.with_user(self.user_a).create_article('private', parent_id=private.id)
        child = self.Article.browse(child_id)
        self.assertEqual(child.category, 'private')
        with self.assertRaises(AccessError):
            child.with_user(self.user_b).read(['name'])
        # nobody else adds a sub-article to it
        with self.assertRaises(AccessError):
            self.Article.with_user(self.user_b).create({'name': 'Intruder', 'parent_id': private.id})

    def test_members(self):
        article = self._create_private(self.user_a, name='Plan')
        article.with_user(self.user_a).write({
            'member_ids': [Command.create({'user_id': self.user_b.id, 'permission': 'read'})],
        })
        self.assertEqual(article.category, 'shared')
        as_b = article.with_user(self.user_b)
        self.assertEqual(as_b.name, 'Plan')
        self.assertFalse(as_b.user_can_write)
        with self.assertRaises(AccessError):
            as_b.write({'name': 'Changed'})
        # a reader does not change the members either
        with self.assertRaises(AccessError):
            as_b.member_ids.write({'permission': 'write'})
        # as an editor, Bob edits it
        article.member_ids.filtered(lambda m: m.user_id == self.user_b).with_user(self.user_a).write(
            {'permission': 'write'})
        self.assertTrue(as_b.user_can_write)
        as_b.write({'name': 'Plan v2'})
        self.assertEqual(article.name, 'Plan v2')
        # the knowledge administrator reaches the shared articles
        self.assertEqual(article.with_user(self.manager).name, 'Plan v2')

    def test_company_wide_permission(self):
        article = self._create_workspace(self.user_a, permission='write')
        self.assertEqual(article.category, 'workspace')
        article.with_user(self.user_b).write({'name': 'Edited by Bob'})

        article.with_user(self.user_a).internal_permission = 'read'
        as_b = article.with_user(self.user_b)
        self.assertEqual(as_b.name, 'Edited by Bob')
        with self.assertRaises(AccessError):
            as_b.write({'name': 'Again'})

        article.with_user(self.user_a).internal_permission = 'none'
        self.assertFalse(self.Article.with_user(self.user_b).search([('id', '=', article.id)]))
        with self.assertRaises(AccessError):
            as_b.read(['name'])

    def test_inheritance(self):
        parent = self._create_workspace(self.user_a, permission='read')
        child = self.Article.with_user(self.user_a).create({'name': 'Child', 'parent_id': parent.id})
        grandchild = self.Article.with_user(self.user_a).create({'name': 'Grandchild', 'parent_id': child.id})
        self.assertEqual(grandchild.eff_internal_permission, 'read')
        self.assertEqual(grandchild.eff_write_user_ids, self.user_a)
        with self.assertRaises(AccessError):
            grandchild.with_user(self.user_b).write({'name': 'No'})

        # a member of the parent reaches the whole branch
        parent.with_user(self.user_a).write({
            'member_ids': [Command.create({'user_id': self.user_b.id, 'permission': 'write'})],
        })
        grandchild.with_user(self.user_b).write({'name': 'Yes'})

        # the parent closed to the company closes the branch
        parent.with_user(self.user_a).write({
            'internal_permission': 'none',
            'member_ids': [Command.unlink(parent.member_ids.filtered(lambda m: m.user_id == self.user_b).id)],
        })
        self.assertEqual(grandchild.eff_internal_permission, 'none')
        with self.assertRaises(AccessError):
            grandchild.with_user(self.user_b).read(['name'])

        # a sub-article with its own access does not follow its parent
        child.with_user(self.user_a).write({'inherit_access': False, 'internal_permission': 'read',
                                            'member_ids': [Command.create({'user_id': self.user_a.id})]})
        self.assertEqual(child.with_user(self.user_b).name, 'Child')
        self.assertEqual(grandchild.with_user(self.user_b).name, 'Yes')
        with self.assertRaises(AccessError):
            parent.with_user(self.user_b).read(['name'])

    def test_needs_an_editor(self):
        article = self._create_workspace(self.user_a, permission='write')
        with self.assertRaises(ValidationError):
            article.write({'internal_permission': 'read', 'member_ids': [Command.clear()]})

    def test_comment_as_reader(self):
        article = self._create_workspace(self.user_a, permission='read')
        article.with_user(self.user_b).message_post(body='Looks good', message_type='comment')
        self.assertIn('Looks good', article.message_ids[0].body)
