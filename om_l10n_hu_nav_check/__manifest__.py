{
    'name': 'Hungary - NAV Online Invoice Check',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Customer invoices and credit notes of a period against the NAV Online Invoice: not sent, rejected, '
               'timed out, with warnings, waiting or confirmed, and the differences with the amounts sent',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['l10n_hu_edi', 'om_l10n_hu_vat', 'om_dynamic_reports'],
    'data': [
        'views/menu.xml',
    ],
}
