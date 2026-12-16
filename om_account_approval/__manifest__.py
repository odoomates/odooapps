{
    'name': 'Odoo 20 Accounting Approvals',
    'version': '20.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Vendor bills, credit notes, journal entries and payments posted only once approved',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['account', 'om_approval'],
    'data': [
        'views/account_journal_views.xml',
        'views/account_move_views.xml',
        'views/account_payment_views.xml',
    ],
    'auto_install': True,
    'images': ['static/description/banner.gif'],
}
