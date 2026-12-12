from odoo.tests import tagged

from .common import KnowledgeCommon


@tagged('post_install', '-at_install')
class TestKnowledgeHistory(KnowledgeCommon):

    def test_history_and_restore(self):
        article = self._create_workspace(self.user_a, body='<p>Version one</p>')
        as_a = article.with_user(self.user_a)
        as_a.write({'body': '<p>Version two</p>'})
        as_a.write({'body': '<p>Version three</p>'})
        revisions = article.html_field_history_metadata['body']
        self.assertEqual(len(revisions), 2)
        self.assertEqual(revisions[0]['create_uid'], self.user_a.id)

        # the oldest revision gives the first content back
        oldest = revisions[-1]['revision_id']
        old_content = as_a.html_field_history_get_content_at_revision('body', oldest)
        self.assertIn('Version one', old_content)
        self.assertIn('Version one', as_a.html_field_history_get_comparison_at_revision('body', oldest))

        # restoring is writing the old content back: the current one stays in the history
        as_a.write({'body': old_content})
        self.assertIn('Version one', article.body)
        self.assertEqual(len(article.html_field_history_metadata['body']), 3)
        self.assertIn('Version three', as_a.html_field_history_get_content_at_revision(
            'body', article.html_field_history_metadata['body'][0]['revision_id']))

    def test_reader_sees_history(self):
        article = self._create_workspace(self.user_a, permission='read', body='<p>One</p>')
        article.with_user(self.user_a).write({'body': '<p>Two</p>'})
        as_b = article.with_user(self.user_b)
        revision = as_b.html_field_history_metadata['body'][0]['revision_id']
        self.assertIn('One', as_b.html_field_history_get_content_at_revision('body', revision))
