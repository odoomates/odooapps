{
    'name': 'Qatar - Cheque Printing',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Qatari cheque layout with the amount in words in Arabic and English, riyals and dirhams, on the '
               'configurable cheque formats',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['qa'],
    'images': ['static/description/banner.gif'],
    'depends': ['om_account_check_printing', 'l10n_qa'],
    'data': [
        'data/check_format_data.xml',
        'views/check_format_views.xml',
    ],
}
