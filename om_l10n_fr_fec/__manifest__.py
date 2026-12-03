{
    'name': 'FEC France - Import, Export and Validation',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French FEC (Fichier des Ecritures Comptables): import a FEC into Odoo, export the FEC of a company '
               'and check a FEC file before sending it to the tax administration (DGFiP)',
    'description': 'Import the journal entries of a French FEC file (simulation first, missing journals, accounts '
                   'and partners on request, duplicates detected, lettering kept), export the FEC of a company with '
                   'the Odoo engine (opening balances, UTF-8 or ISO-8859-15) and check the 18 columns, dates, '
                   'amounts and balances of any FEC file.',
    'author': 'Joachim Buron Pilâtre, Odoo Mates',
    'maintainer': 'Odoo Mates, Joachim Buron Pilâtre <jbpilatre@gmail.com>',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': ['l10n_fr_account'],
    'data': [
        'security/ir.access.csv',
        'views/fec_import_views.xml',
        'views/fec_validator_views.xml',
        'views/account_fr_fec_menu.xml',
    ],
    'installable': True,
    'application': False,
}
