{
    'name': 'Review View - Vendor Bills',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Check draft vendor bills one at a time against their scan: post, edit or cancel with one key',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_web_review', 'account'],
    'data': [
        'views/account_move_views.xml',
    ],
    'auto_install': True,
}
