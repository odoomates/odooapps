{
    'name': 'Chile - F29 Monthly Records',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Monthly F29 of Chile from the books: VAT debits and credits by document type, common-use VAT in '
               'proportion, credit carried forward updated by the UTM, honorarios withholding, PPM, total to pay, '
               'checks, Excel and PDF',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['cl'],
    'depends': ['l10n_cl', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'views/f29_views.xml',
        'views/utm_views.xml',
        'views/res_config_settings_views.xml',
        'report/f29_report.xml',
        'views/menu.xml',
    ],
}
