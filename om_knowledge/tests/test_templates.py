from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import KnowledgeCommon


@tagged('post_install', '-at_install')
class TestKnowledgeTemplates(KnowledgeCommon):

    def test_built_in_templates(self):
        for xmlid in ('template_meeting_notes', 'template_how_to', 'template_project_plan'):
            template = self.env.ref(f'om_knowledge.{xmlid}')
            self.assertTrue(template.body)
            self.assertTrue(template.icon)

    def test_article_from_template(self):
        template = self.env.ref('om_knowledge.template_meeting_notes')
        Article = self.Article.with_user(self.user_b)
        article = Article.browse(Article.create_article('workspace', template_id=template.id))
        self.assertEqual(article.name, template.name)
        self.assertEqual(article.icon, template.icon)
        self.assertIn('Action Items', article.body)
        self.assertEqual(article.category, 'workspace')

        action = template.with_user(self.user_b).action_use_template()
        private = self.Article.browse(action['res_id'])
        self.assertEqual(private.category, 'private')
        self.assertEqual(private.eff_write_user_ids, self.user_b)

    def test_manage_templates(self):
        Template = self.env['om.knowledge.template']
        with self.assertRaises(AccessError):
            Template.with_user(self.user_b).create({'name': 'Mine'})
        article = self._create_workspace(self.manager, name='Onboarding', body='<p>Steps</p>')
        action = article.with_user(self.manager).action_save_as_template()
        template = Template.browse(action['res_id'])
        self.assertEqual(template.name, 'Onboarding')
        self.assertIn('Steps', template.body)
