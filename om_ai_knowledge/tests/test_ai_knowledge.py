from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.om_ai.models.om_ai import OmAi
from odoo.addons.om_ai_knowledge.models import om_ai_knowledge_vector
from odoo.addons.om_ai_knowledge.models.article_text import article_lines, article_passages, search_form

ARTICLE = 'om.knowledge.article'
# subjects of the fake embeddings model: texts about the same one are close
SUBJECTS = (('holiday', 'leave', 'vacation'), ('laptop', 'computer'), ('zebra',))


@tagged('post_install', '-at_install')
class TestAiKnowledge(TransactionCase):
    """What the AI finds in the articles, and what it never does."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups = 'base.group_user,om_ai.group_ai_user'
        cls.user = new_test_user(cls.env, login='ai_know_user', groups=groups)
        cls.other = new_test_user(cls.env, login='ai_know_other', groups=groups)
        cls.manager = new_test_user(
            cls.env, login='ai_know_manager', groups=groups + ',om_knowledge.group_om_knowledge_manager')
        cls.env.company.write({'om_ai_embeddings_model_id': False, 'om_ai_paused': False})
        cls.Article = cls.env[ARTICLE].with_context(tracking_disable=False)
        cls.Passage = cls.env['om.ai.knowledge.passage']
        cls.open = cls.article('Quokka holidays', '<h2>Asking</h2><p>Ask the quokka desk two weeks before.</p>')
        cls.shared = cls.article('Shared plan', '<p>The quokka budget is 77123.</p>', cls.user)
        cls.shared.member_ids = [Command.create({'user_id': cls.other.id, 'permission': 'read'})]
        cls.private = cls.article('My quokka diary', '<p>quokka secret 88123</p>', cls.user)

    def setUp(self):
        super().setUp()
        om_ai_knowledge_vector._silent_until.clear()
        self.sent = []

    @classmethod
    def article(cls, name, body, owner=None, **values):
        """An article of the workspace, or a private one of ``owner``."""
        access = {'internal_permission': 'none', 'member_ids': [
            Command.create({'user_id': owner.id, 'permission': 'write'})]} if owner else {}
        return cls.Article.create({'name': name, 'body': body, **access, **values})

    def update(self):
        with self.enter_registry_test_mode():
            self.env.ref('om_ai_knowledge.ir_cron_om_ai_knowledge').method_direct_trigger()

    def run_tool(self, code, user=None, **arguments):
        self.env.invalidate_all()
        tool = self.env['om.ai.tool'].with_user(user or self.user)._get_available(codes=[code])
        self.assertTrue(tool, code)
        return tool._execute(arguments)

    def find(self, query='quokka', user=None):
        result = self.run_tool('search_articles', user, query=query)
        self.assertNotIn('error', result)
        return {row['id'] for row in result['records']}

    def ours(self):
        return self.open | self.shared | self.private

    def passages(self, articles):
        return self.Passage.search([('article_id', 'in', articles.ids)])

    def an_hour_later(self):
        """All the changes of a test have the same date, the one of its transaction."""
        self.env.flush_all()
        self.env.cr.execute("UPDATE om_knowledge_article SET write_date = write_date - interval '1 hour'")
        self.env.cr.execute("UPDATE om_ai_knowledge_passage SET source_date = source_date - interval '1 hour'")
        self.env.invalidate_all()

    def embeddings(self):
        """Give the company an embeddings model; what it is sent is in self.sent."""
        provider = self.env['om.ai.provider'].create({
            'name': 'Test', 'preset': 'openai', 'api_type': 'openai_compatible', 'base_url': 'http://127.0.0.1:9/v1'})
        self.env.company.om_ai_embeddings_model_id = self.env['om.ai.model'].create({
            'name': 'embed', 'model_id': 'embed', 'provider_id': provider.id, 'cap_embeddings': True})

        def embed(engine, texts, model=None, feature=None):
            engine._ai_check_ready()
            single = isinstance(texts, str)
            self.sent += [texts] if single else texts
            vectors = [[0.01, *(float(any(word in text.lower() for word in subject)) for subject in SUBJECTS)]
                       for text in ([texts] if single else texts)]
            return vectors[0] if single else vectors
        patcher = patch.object(OmAi, '_ai_embed', embed)
        patcher.start()
        self.addCleanup(patcher.stop)

    # ------------------------------------------------------------------
    # Who finds what
    # ------------------------------------------------------------------
    def test_access_of_the_user(self):
        for indexed in (False, True):
            if indexed:
                self.update()
            self.assertEqual(self.find(), {self.open.id, self.shared.id}, indexed)
            self.assertEqual(self.find(user=self.other), {self.open.id, self.shared.id})
            self.assertEqual(self.find(user=self.manager), {self.open.id, self.shared.id})
        self.assertEqual(self.find('77123', self.other), {self.shared.id})
        self.shared.member_ids.filtered(lambda member: member.user_id == self.other).unlink()
        self.assertFalse(self.find('77123', self.other), 'removed member')
        self.assertFalse(self.find('77123', self.manager), 'it is private now')
        # an article moved under a private one goes away with it
        child = self.article('Quokka child', '<p>quokka 99123</p>')
        self.update()
        self.assertEqual(self.find('99123', self.other), {child.id})
        child.write({'parent_id': self.private.id})
        self.assertFalse(self.find('99123', self.other))
        self.assertFalse(self.passages(child))

    def test_answer_and_reading(self):
        child = self.article('Kangaroo', '<p>%s</p>' % '</p><p>'.join('jump %s' % i for i in range(3000)),
                             parent_id=self.open.id)
        self.private.write({'internal_permission': 'read'})
        below = self.article('Wallaby', '<p>wallaby</p>', parent_id=self.private.id, inherit_access=False)
        self.private.write({'internal_permission': 'none'})
        self.update()
        row = self.run_tool('search_articles', query='kangaroo')['records'][0]
        self.assertEqual((row['id'], row['path']), (child.id, 'Quokka holidays'))
        self.assertTrue(row['last_change'])
        row = self.run_tool('search_articles', query='wallaby', user=self.other)['records'][0]
        self.assertEqual(row['id'], below.id)
        self.assertNotIn('path', row, 'the parent may not be read')
        first = self.run_tool('read_article', article_id=child.id)['records'][0]
        last = self.run_tool('read_article', article_id=child.id, part=first['parts'])['records'][0]
        self.assertTrue(first['text'].startswith('jump 0'))
        self.assertTrue(last['text'].endswith('jump 2999'))
        self.assertIn('error', self.run_tool('read_article', article_id=self.shared.id, user=self.manager,
                                             part=2))
        self.assertIn('error', self.run_tool('read_article', article_id=self.private.id, user=self.other))
        child.action_archive()
        self.assertNotIn(child.id, self.find('kangaroo'))
        self.assertIn('error', self.run_tool('read_article', article_id=child.id))

    # ------------------------------------------------------------------
    # Private articles and the tick
    # ------------------------------------------------------------------
    def assert_away(self, article, user):
        """No tool tells the text or the title of the article."""
        message = article.with_user(self.env.ref('base.user_root')).message_post(body='chatter 55123')
        attachment = self.env['ir.attachment'].create({
            'name': 'a.txt', 'raw': b'file 55123', 'res_model': ARTICLE, 'res_id': article.id})
        comment = self.env['om.knowledge.comment'].create({'article_id': article.id, 'quote': 'quote 55123'})
        child = self.article('Below 55123', '<p>child</p>', parent_id=article.id)
        self.env.flush_all()

        def rows(model, *filters, **options):
            return self.run_tool('search_records', user, model=model, filters=[
                {'field': field, 'operator': operator, 'value': value} for field, operator, value in filters],
                **options)
        name = article.name
        for result in (
                rows(ARTICLE, ('id', 'in', (article | child).ids), fields=['name', 'body', 'parent_id']),
                rows('mail.message', ('id', '=', message.id), fields=['body', 'record_name']),
                rows('om.knowledge.comment', ('id', '=', comment.id), fields=['quote', 'article_id']),
                rows('om.knowledge.article.member', ('article_id', '=', article.id), fields=['article_id']),
                rows(ARTICLE, ('parent_id.name', 'ilike', name)),
                rows('om.knowledge.article.member', ('article_id.name', '=', name)),
        ):
            self.assertFalse(result.get('records'), result)
        for code, arguments in (
                ('read_record', {'model': ARTICLE, 'record_id': article.id}),
                ('read_article', {'article_id': article.id}),
                ('list_attachments', {'model': ARTICLE, 'record_id': article.id}),
                ('read_attachment', {'attachment_id': attachment.id})):
            self.assertIn('error', self.run_tool(code, user, **arguments), code)
        self.assertEqual(self.env['om.ai.tool'].with_user(user)._ai_display_name(article), '#%s' % article.id)
        self.assertEqual(self.env['om.ai.tool'].with_user(user)._ai_display_name(message), '#%s' % message.id)

    def test_private_is_off_and_personal(self):
        self.assertFalse(self.user.om_ai_private_articles)
        self.assert_away(self.private, self.user)
        for person in (self.manager, self.env.ref('base.user_admin')):
            with self.assertRaises(AccessError):
                self.user.with_user(person).write({'om_ai_private_articles': True})
        self.user.with_user(self.user).write({'om_ai_private_articles': True})
        self.manager.with_user(self.manager).write({'om_ai_private_articles': True})
        self.update()
        self.assertEqual(self.find('88123'), {self.private.id})
        self.assertFalse(self.find('88123', self.manager))
        self.assertFalse(self.find('88123', self.other))
        self.assertFalse(self.passages(self.private), 'never in the table')

    def test_not_for_the_ai(self):
        self.update()
        with self.assertRaises(AccessError):
            self.shared.with_user(self.other).write({'om_ai_hidden': True})
        child = self.article('Quokka below', '<p>quokka</p>', parent_id=self.open.id)
        self.open.with_user(self.user).write({'om_ai_hidden': True})
        self.assertFalse(self.passages(self.open | child))
        self.assertEqual(self.find(), {self.shared.id})
        self.assert_away(self.open, self.user)
        # nor can the AI open an article to itself
        with self.assertRaises(ValueError):
            self.env['om.ai.tool'].with_user(self.user)._ai_values(self.Article, {'om_ai_hidden': False})
        self.open.om_ai_hidden = False
        self.assertIn(child.id, self.find())

    def test_privacy_rules(self):
        self.update()

        def fields_of(*names):
            return [Command.set([self.env['ir.model.fields']._get(ARTICLE, name).id for name in names])]
        rule = self.env['om.ai.privacy.rule'].create({
            'model_id': self.env['ir.model']._get_id(ARTICLE), 'protection': 'parts',
            'record_domain': "[('name', '!=', 'Shared plan')]"})
        self.assertEqual(self.find(), {self.open.id})
        rule.write({'record_domain': False, 'hidden_field_ids': fields_of('name')})
        self.assertNotIn(self.open.id, self.find('holidays'), 'found by its title')
        self.assertNotIn('Quokka holidays', str(self.run_tool('search_articles', query='desk')))
        rule.hidden_field_ids = fields_of('body')
        self.assertIn('error', self.run_tool('search_articles', query='quokka'))
        self.assertIn('error', self.run_tool('read_article', article_id=self.open.id))
        rule.protection = 'model'
        self.assertFalse(self.env['om.ai.tool'].with_user(self.user)._get_available(codes=['search_articles']))

    # ------------------------------------------------------------------
    # The table of passages and the embeddings
    # ------------------------------------------------------------------
    def test_passages_follow_the_articles(self):
        self.update()
        self.assertTrue(self.passages(self.open))
        with self.assertRaises(AccessError):
            self.Passage.with_user(self.manager).search([])
        self.an_hour_later()
        self.open.body = '<p>The emu desk.</p>'
        self.assertNotIn(
            self.open.id, self.find('asking two weeks before'), 'the old text is not found, updated or not')
        self.assertEqual(self.find('emu'), {self.open.id})
        self.update()
        self.assertEqual(self.passages(self.open).mapped('content'), ['The emu desk.'])
        self.open.action_archive()
        self.assertFalse(self.passages(self.open))
        self.shared.member_ids.filtered(lambda member: member.user_id == self.other).unlink()
        self.assertFalse(self.passages(self.shared), 'private since it has one member')

    def test_embeddings(self):
        self.embeddings()
        self.assertFalse(self.sent, 'nothing is sent while saving')
        self.update()
        self.assertIn('quokka desk', str(self.sent))
        self.assertNotIn('88123', str(self.sent), 'private articles are never sent')
        self.assertIn(self.open.id, self.find('vacation'), 'another word for the same thing')
        self.sent.clear()
        self.update()
        self.assertFalse(self.sent)
        self.an_hour_later()
        self.open.body = '%s<p>%s</p>' % (self.open.body, 'zebra ' * 300)
        self.update()
        self.assertTrue(self.sent)
        self.assertTrue(all('zebra' in text for text in self.sent), 'only the passages that changed')
        # a privacy rule closes the embeddings too
        self.env['om.ai.privacy.rule'].create({'model_id': self.env['ir.model']._get_id(ARTICLE)})
        self.update()
        self.assertFalse(self.env['om.ai.knowledge.vector'].search([]))

    def test_pause_and_failures_wait(self):
        self.embeddings()
        self.env.company.om_ai_paused = True
        self.update()
        self.assertFalse(self.sent)
        self.assertTrue(self.passages(self.open), 'the words are searched all the same')
        self.env.company.om_ai_paused = False
        with patch.object(OmAi, '_ai_embed', side_effect=UserError('busy')):
            self.update()
            self.assertEqual(self.find(), {self.open.id, self.shared.id})
        self.assertFalse(self.env['om.ai.knowledge.vector'].search([]))
        for _run in range(100):
            self.update()
            if not self.env['om.ai.knowledge.vector']._next_passages(
                    self.env['om.ai.knowledge.vector']._model_key(self.env.company.om_ai_embeddings_model_id),
                    self.env['om.ai.knowledge.vector']._open_to_provider()):
                break
        self.assertIn('quokka desk', str(self.sent))
        with patch.object(OmAi, '_ai_embed', side_effect=UserError('busy')):
            self.assertEqual(self.find('77123'), {self.shared.id}, 'by words when the provider is down')

    # ------------------------------------------------------------------
    # The text
    # ------------------------------------------------------------------
    def test_text_of_an_article(self):
        body = '''<h1>Steps</h1><ol><li><p>First</p></li><li>Second <b>one</b></li></ol>
            <!-- a comment --><p style="display: none">hidden</p><p class="d-none">hidden</p>
            <p t-if="x">template</p><script>code()</script>
            <div data-embedded="omKnowledgeView" data-embedded-props="{}">view</div>
            <div data-embedded="toggleBlock"><div data-embedded-editable="title">Fold</div>
            <div data-embedded-editable="content"><p>Inside</p></div></div>
            <table><tr><td><p>A</p></td><td>B</td></tr></table>'''
        self.assertEqual(article_lines(body), [
            ('Steps', 'Steps'), ('Steps', '1. First'), ('Steps', '2. Second one'), ('Steps', 'Fold'),
            ('Steps', 'Inside'), ('Steps', 'A | B')])
        self.assertEqual(article_passages(''), [('', '')])
        self.assertEqual(search_form('Procédure_N°2'), 'procedure n 2')
        article = self.article('休暇', '<p>有給休暇の申請方法</p>')
        self.assertEqual(self.find('休暇の申請'), {article.id})
        self.update()
        self.assertEqual(self.find('申請'), {article.id})
