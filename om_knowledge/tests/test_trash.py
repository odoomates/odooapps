from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import KnowledgeCommon


@tagged('post_install', '-at_install')
class TestKnowledgeTrash(KnowledgeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Article = cls.Article.with_user(cls.user_a)
        cls.parent = cls._create_workspace(cls.user_a, name='Parent')
        cls.child = Article.create({'name': 'Child', 'parent_id': cls.parent.id})
        cls.grandchild = Article.create({'name': 'Grandchild', 'parent_id': cls.child.id})

    def test_trash_and_restore_branch(self):
        self.parent.with_user(self.user_a).action_archive()
        self.assertFalse((self.parent | self.child | self.grandchild).filtered('active'))
        self.assertNotIn(self.parent.id, [a['id'] for a in self.Article.with_user(self.user_a).get_tree()['articles']])
        trash = self.Article.with_user(self.user_a).with_context(active_test=False).search(
            [('active', '=', False), ('id', 'in', (self.parent | self.child).ids)])
        self.assertEqual(len(trash), 2)

        self.parent.with_user(self.user_a).action_unarchive()
        self.assertTrue(all((self.parent | self.child | self.grandchild).mapped('active')))
        self.assertEqual(self.grandchild.parent_id, self.child)

    def test_restore_child_alone(self):
        self.parent.with_user(self.user_a).action_archive()
        self.child.with_user(self.user_a).action_unarchive()
        # the parent is still in the trash: the child goes back at the top of its section
        self.assertTrue(self.child.active)
        self.assertTrue(self.grandchild.active)
        self.assertFalse(self.parent.active)
        self.assertFalse(self.child.parent_id)
        self.assertEqual(self.child.category, 'workspace')
        self.assertIn(self.user_a, self.child.eff_write_user_ids)

    def test_trash_needs_write_access(self):
        article = self._create_workspace(self.user_a, permission='read')
        with self.assertRaises(AccessError):
            article.with_user(self.user_b).action_archive()

    def test_delete_permanently(self):
        self.parent.with_user(self.user_a).action_archive()
        self.parent.with_user(self.user_a).action_delete_permanently()
        self.assertFalse(self.Article.with_context(active_test=False).search(
            [('id', 'in', (self.parent | self.child | self.grandchild).ids)]))
