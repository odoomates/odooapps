{
    'name': 'Compare View',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Compare records side by side in any app: select 2 to 6 records in a list and choose Compare, '
               'differences highlighted, best values marked, pin a reference, export to Excel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['web'],
    'assets': {
        'web.assets_backend': [
            'om_web_compare/static/src/list/**/*',
        ],
        'web.assets_backend_lazy': [
            'om_web_compare/static/src/view/**/*',
        ],
    },
}
