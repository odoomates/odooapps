{
    'name': 'Hungary - Recapitulative Statement (A60)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian recapitulative statement (form A60): goods and services with EU partners per VAT number, '
               'monthly or quarterly, in thousand HUF, triangular transactions, corrections, checks and comparison '
               'with the VAT return, PDF and Excel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['om_l10n_hu_vat'],
    'data': [
        'security/ir.access.csv',
        'report/a60_report.xml',
        'views/a60_views.xml',
        'views/menu.xml',
    ],
}
