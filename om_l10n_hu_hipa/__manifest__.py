{
    'name': 'Hungary - Local Business Tax',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Yearly working paper of the Hungarian local business tax: net sales less the deductible items from the '
               'books, shared between the municipalities with the rate of each one, advances paid, balance and next '
               'advances, PDF and Excel',
    'description': 'The local business tax (helyi iparuzesi ado) of a year from the books: net sales, cost of goods '
                   'sold and intermediated services with the limits above 500 million HUF, subcontractors, materials '
                   'and research, or the simplified basis of small businesses. The tax base is shared between the '
                   'municipalities of the seat and of the sites by the shares you enter, at the rate of each '
                   'municipality (2% at most), less 7.5% of the road tolls and the other reductions; advances paid, '
                   'balance and the advances of September and March. The accounts of each item can be changed. PDF '
                   'and Excel; nothing is sent and no entry is posted.',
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
    'installable': True,
    'application': False,
}
