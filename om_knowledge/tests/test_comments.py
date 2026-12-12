from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.om_knowledge.models.article_comment import body_text, find_anchor

from .common import KnowledgeCommon

BODY = ('<h2>Leave</h2><p>Ask your manager two weeks before the leave.</p>'
        '<p>Sick leave needs a note from a doctor.</p>')


@tagged('post_install', '-at_install')
class TestComments(KnowledgeCommon):

    def _comment(self, article, user, quote, body='Is this right?'):
        """Comment on ``quote`` as the browser does: with the text around it."""
        text = body_text(article.body)
        start = text.index(quote)
        threads = article.with_user(user).add_comment(
            quote, text[max(start - 40, 0):start], text[start + len(quote):start + len(quote) + 40], body)
        return threads[-1]

    def _thread(self, article, user, thread_id):
        return next(t for t in article.with_user(user).get_comments() if t['id'] == thread_id)

    def test_anchor_follows_the_text(self):
        article = self._create_workspace(self.user_a, body=BODY)
        thread = self._comment(article, self.user_b, 'two weeks')
        self.assertFalse(thread['detached'])
        self.assertEqual(thread['messages'][0]['author'], 'Bob Reader')
        comment = self.env['om.knowledge.comment'].browse(thread['id'])
        # text added before and after: still found, at its new place
        article.body = '<p>New intro.</p>' + BODY.replace('before the leave', 'before the leave starts')
        text = body_text(article.body)
        start, end = comment._get_anchor(text)
        self.assertEqual(text[start:end], 'two weeks')
        self.assertFalse(self._thread(article, self.user_a, thread['id'])['detached'])
        # the commented words themselves edited: found again between the same neighbours
        article.body = article.body.replace('two weeks', 'three full weeks')
        text = body_text(article.body)
        start, end = comment._get_anchor(text)
        self.assertEqual(text[start:end], 'three full weeks')
        # the whole sentence removed: the thread is detached, not lost
        article.body = '<p>New intro.</p><p>Sick leave needs a note from a doctor.</p>'
        thread = self._thread(article, self.user_a, thread['id'])
        self.assertTrue(thread['detached'])
        self.assertEqual(thread['quote'], 'two weeks')

    def test_anchor_picks_the_right_occurrence(self):
        text = 'leave one. other text. leave two.'
        self.assertEqual(find_anchor(text, 'leave', 'other text. ', ' two.'), (23, 28))
        self.assertEqual(find_anchor(text, 'leave', '', ' one.'), (0, 5))
        self.assertIsNone(find_anchor(text, 'holiday'))

    def test_embedded_blocks_are_not_text(self):
        body = ('<p>Before</p><div data-embedded="omKnowledgeView" data-embedded-props="{}">Rows</div>'
                '<p>After</p>')
        self.assertEqual(body_text(body), 'BeforeAfter')

    def test_readers_comment_and_reply(self):
        article = self._create_workspace(self.user_a, permission='read', body=BODY)
        thread = self._comment(article, self.user_b, 'Sick leave')
        comment = self.env['om.knowledge.comment'].browse(thread['id'])
        threads = comment.with_user(self.user_a).reply('Yes, from the first day.')
        self.assertEqual(
            [m['author'] for m in threads[0]['messages']], ['Bob Reader', 'Alice Writer'])
        # anybody who reads the article resolves and reopens
        self.assertTrue(comment.with_user(self.user_b).action_resolve()[0]['is_resolved'])
        self.assertEqual(comment.resolved_uid, self.user_b)
        # a reply reopens the thread
        comment.with_user(self.user_a).reply('One more thing.')
        self.assertFalse(comment.is_resolved)
        # the reader may not delete the thread of somebody else, nor change their message
        own = self._comment(article, self.user_a, 'a doctor')
        with self.assertRaises(AccessError):
            self.env['om.knowledge.comment'].browse(own['id']).with_user(self.user_b).unlink()
        with self.assertRaises(AccessError):
            comment.message_ids[1].with_user(self.user_b).write({'body': 'Changed'})
        # nor the text a comment is about
        with self.assertRaises(AccessError):
            comment.with_user(self.user_b).write({'quote': 'Other'})
        # the editor of the article may delete any thread
        comment.with_user(self.user_a).unlink()
        self.assertFalse(comment.exists())

    def test_author_cannot_be_faked(self):
        article = self._create_workspace(self.user_a, body=BODY)
        thread = self._comment(article, self.user_b, 'Leave')
        message = self.env['om.knowledge.comment.message'].with_user(self.user_b).create({
            'comment_id': thread['id'], 'body': 'Signed by Alice', 'author_id': self.user_a.id})
        self.assertEqual(message.author_id, self.user_b)

    def test_private_comments_stay_private(self):
        private = self._create_private(self.user_a, body=BODY)
        thread = self._comment(private, self.user_a, 'two weeks')
        Comment = self.env['om.knowledge.comment'].with_user(self.user_b)
        Message = self.env['om.knowledge.comment.message'].with_user(self.user_b)
        self.assertFalse(Comment.search([('id', '=', thread['id'])]))
        self.assertFalse(Message.search([('comment_id', '=', thread['id'])]))
        with self.assertRaises(AccessError):
            private.with_user(self.user_b).get_comments()
        with self.assertRaises(AccessError):
            private.with_user(self.user_b).add_comment('two weeks', '', '', 'Hello')
        with self.assertRaises(AccessError):
            Message.create({'comment_id': thread['id'], 'body': 'Sneaky'})
