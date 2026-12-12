{
    'name': 'Odoo Mates Knowledge Website',
    'version': '20.0.1.0.0',
    'category': 'Website/Website',
    'summary': 'Publish knowledge articles on your website: a public help center with search, '
               'sub-article navigation and SEO settings',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_knowledge', 'website'],
    'data': [
        'data/website_menu_data.xml',
        'views/article_views.xml',
        'views/knowledge_templates.xml',
    ],
    'demo': ['demo/om_knowledge_website_demo.xml'],
    'assets': {
        'web.assets_frontend': [
            'om_knowledge_website/static/src/scss/knowledge_website.scss',
        ],
    },
}
