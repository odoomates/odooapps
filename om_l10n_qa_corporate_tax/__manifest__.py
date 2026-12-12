{
    'name': 'Qatar - Corporate Income Tax',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Qatar corporate income tax working paper: accounting profit, tax adjustments, losses carried '
               'forward, exempt share of Qatari and GCC owners, 10 % tax, figures for the Dhareeba return, '
               'reconciliation, Excel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['qa'],
    'depends': ['l10n_qa', 'om_account_ifrs'],
    'data': [
        'security/ir.access.csv',
        'data/cit_category_data.xml',
        'views/cit_return_views.xml',
        'views/cit_category_views.xml',
        'views/menu.xml',
    ],
}
