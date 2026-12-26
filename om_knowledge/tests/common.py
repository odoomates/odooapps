from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user


class KnowledgeCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Article = cls.env['om.knowledge.article']
        cls.user_a = new_test_user(cls.env, login='om_knowledge_a', name='Alice Writer')
        cls.user_b = new_test_user(cls.env, login='om_knowledge_b', name='Bob Reader')
        cls.manager = new_test_user(
            cls.env, login='om_knowledge_manager', name='Kim Manager',
            groups='base.group_user,om_knowledge.group_om_knowledge_manager')

    @classmethod
    def _create_private(cls, user, **vals):
        """A private article of ``user``, created by them."""
        article_id = cls.Article.with_user(user).create_article('private')
        article = cls.Article.browse(article_id)
        if vals:
            article.with_user(user).write(vals)
        return article

    @classmethod
    def _create_workspace(cls, user, permission='write', **vals):
        return cls.Article.with_user(user).create(dict({
            'name': 'Workspace article',
            'internal_permission': permission,
            'member_ids': [Command.create({'user_id': user.id, 'permission': 'write'})],
        }, **vals))
