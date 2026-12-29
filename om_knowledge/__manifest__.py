{
    'name': 'Odoo Mates Knowledge',
    'version': '19.0.1.0.1',
    'category': 'Productivity/Knowledge',
    'summary': 'Knowledge base and wiki: nested articles in Workspace, Shared and Private sections, rich editor, '
               'access per article, version history, full-text search, templates, trash and comments',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['mail', 'html_editor'],
    'data': [
        'security/om_knowledge_security.xml',
        'security/ir.model.access.csv',
        'security/om_knowledge_rules.xml',
        'data/om_knowledge_template_data.xml',
        'data/om_knowledge_data.xml',
        'views/article_views.xml',
        'views/template_views.xml',
        'views/menus.xml',
    ],
    'demo': ['demo/om_knowledge_demo.xml'],
    'assets': {
        'web.assets_backend': [
            'om_knowledge/static/src/**/*',
        ],
    },
    'application': True,
}
