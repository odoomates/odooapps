{
    'name': 'Review View',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Review view for any app: the records of a search one at a time, full screen, with big action '
               'buttons and keyboard shortcuts, the scan beside, to clear a pile of bills, leads or requests fast',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['web'],
    'assets': {
        'web.assets_backend_lazy': [
            'om_web_review/static/src/view/**/*',
        ],
    },
}
