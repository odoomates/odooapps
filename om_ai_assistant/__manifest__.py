{
    'name': 'AI Assistant for Every Record - Ask, Draft and Update',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'A side panel with your own AI beside every form and list: ask about the record, summarise, find what '
               'is missing, draft a reply, and update records after you check each change, with undo',
    'author': 'Odoo Mates, Odoo Mates AI Team',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_ai'],
    'data': [
        'security/ir.access.csv',
        'data/om_ai_assistant_data.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_ai_assistant/static/src/**/*',
        ],
    },
    'application': True,
}
