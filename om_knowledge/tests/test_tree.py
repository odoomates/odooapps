from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .common import KnowledgeCommon


@tagged('post_install', '-at_install')
class TestKnowledgeTree(KnowledgeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Article = cls.Article.with_user(cls.user_a)
        cls.root = cls._create_workspace(cls.user_a, name='Root')
        cls.first = Article.create({'name': 'First', 'parent_id': cls.root.id})
        cls.second = Article.create({'name': 'Second', 'parent_id': cls.root.id})
        cls.third = Article.create({'name': 'Third', 'parent_id': cls.root.id})

    def _children(self, article):
        return article.child_ids.sorted(lambda a: (a.sequence, a.id)).mapped('name')

    def test_new_article_goes_last(self):
        self.assertEqual(self._children(self.root), ['First', 'Second', 'Third'])

    def test_reorder(self):
        self.third.with_user(self.user_a).move_to(self.root.id, before_id=self.first.id)
        self.assertEqual(self._children(self.root), ['Third', 'First', 'Second'])
        self.third.with_user(self.user_a).move_to(self.root.id)
        self.assertEqual(self._children(self.root), ['First', 'Second', 'Third'])

    def test_move_under_another_article(self):
        self.third.with_user(self.user_a).move_to(self.first.id)
        self.assertEqual(self.third.parent_id, self.first)
        self.assertEqual(self.third.root_id, self.root)
        self.assertEqual(self._children(self.root), ['First', 'Second'])
        self.assertTrue(self.third.inherit_access)

    def test_no_cycle(self):
        with self.assertRaises(UserError):
            self.root.with_user(self.user_a).move_to(self.first.id)
        with self.assertRaises(UserError):
            self.root.write({'parent_id': self.first.id})

    def test_move_to_private(self):
        self.first.with_user(self.user_a).move_to(False, section='private')
        self.assertFalse(self.first.parent_id)
        self.assertEqual(self.first.category, 'private')
        self.assertEqual(self.first.eff_write_user_ids, self.user_a)
        with self.assertRaises(AccessError):
            self.first.with_user(self.user_b).read(['name'])

    def test_move_to_workspace_keeps_access(self):
        shared = self._create_private(self.user_a, name='Shared')
        shared.write({'member_ids': [Command.create({'user_id': self.user_b.id, 'permission': 'read'})]})
        child = self.Article.with_user(self.user_a).create({'name': 'Child', 'parent_id': shared.id})
        child.with_user(self.user_a).move_to(False, section='workspace')
        self.assertFalse(child.parent_id)
        self.assertFalse(child.inherit_access)
        self.assertEqual(child.category, 'workspace')
        self.assertEqual(child.internal_permission, 'write')

    def test_move_needs_write_access(self):
        private = self._create_private(self.user_b, name='Bob only')
        with self.assertRaises(AccessError):
            self.first.with_user(self.user_a).move_to(private.id)
        reader_view = self._create_workspace(self.user_a, permission='read', name='Read only')
        with self.assertRaises(AccessError):
            reader_view.with_user(self.user_b).move_to(self.root.id)

    def test_tree_and_favorites(self):
        Article = self.Article.with_user(self.user_b)
        self.first.with_user(self.user_b).action_toggle_favorite()
        self.assertTrue(self.first.with_user(self.user_b).is_favorite)
        self.assertFalse(self.first.with_user(self.user_a).is_favorite)
        self.assertIn(self.first, Article.search([('is_favorite', '=', True)]))
        tree = Article.get_tree()
        self.assertEqual(tree['favorite_ids'], [self.first.id])
        nodes = {node['id']: node for node in tree['articles']}
        self.assertEqual(nodes[self.first.id]['parent_id'], self.root.id)
        self.assertTrue(nodes[self.first.id]['can_write'])
        self.first.with_user(self.user_b).action_toggle_favorite()
        self.assertFalse(self.first.with_user(self.user_b).is_favorite)

    def test_search(self):
        self.second.write({'body': '<p>The <strong>quarterly</strong> budget review</p>'})
        results = self.Article.with_user(self.user_b).search_articles('quarterly budget')
        self.assertEqual([r['id'] for r in results], [self.second.id])
        self.assertIn('quarterly budget', results[0]['snippet'])
        self.assertEqual(results[0]['path'], 'Root')
        # the tags of the text are not searched
        self.assertFalse(self.Article.with_user(self.user_b).search_articles('strong'))
