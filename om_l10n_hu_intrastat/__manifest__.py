{
    'name': 'Hungary - Intrastat',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian Intrastat questionnaires 2010 (dispatches) and 2012 (arrivals) from the invoices, with the '
               'CSV '
               'file of KSH-Elektra',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['om_account_intrastat', 'om_l10n_hu_vat'],
    'data': [
        'views/om_intrastat_views.xml',
    ],
}
