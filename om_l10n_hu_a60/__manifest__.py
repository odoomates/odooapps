{
    'name': 'Hungary - Recapitulative Statement (A60)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian recapitulative statement (form A60): goods and services with EU partners per VAT number, '
               'monthly or quarterly, in thousand HUF, triangular transactions, corrections, checks and comparison '
               'with the VAT return, PDF and Excel',
    'description': 'The Hungarian recapitulative statement (form A60) per month or quarter: one line per EU partner '
                   'and kind of transaction for goods supplied and acquired, services supplied and received, with the '
                   'marks of triangular transactions, customs representatives, tax warehouses and transfers of own '
                   'goods, in thousand HUF. Corrections list only the lines to delete and the new ones. Checks of '
                   'missing or invalid EU VAT numbers, of the 50,000 EUR limit of quarterly statements and of the '
                   'differences with the VAT return (form 65), PDF and Excel to fill in the form of NAV.',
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
    'installable': True,
    'application': False,
}
