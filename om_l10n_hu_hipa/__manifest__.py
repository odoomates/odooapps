{
    'name': 'Hungary - Local Business Tax',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Yearly working paper of the Hungarian local business tax: net sales less the deductible items from the '
               'books, shared between the municipalities with the rate of each one, advances paid, balance and next '
               'advances, PDF and Excel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['om_l10n_hu_vat'],
    'data': [
        'security/ir.access.csv',
        'report/hipa_report.xml',
        'views/hipa_views.xml',
        'views/menu.xml',
    ],
}
