{
    'name': 'AI Answers from Your Knowledge Articles',
    'version': '20.0.1.0.0',
    'category': 'Productivity/Knowledge',
    'summary': 'The AI answers "how do we..." questions from the Knowledge articles the user may read and names its '
               'sources; private articles stay private, and an article can be kept away from the AI',
    'author': 'Odoo Mates, Odoo Mates AI Team',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_ai', 'om_knowledge'],
    'data': [
        'data/om_ai_knowledge_data.xml',
        'views/om_knowledge_article_views.xml',
        'views/res_users_views.xml',
    ],
    'post_init_hook': '_post_init_hook',
    'auto_install': True,
}
