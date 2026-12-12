{
    'name': 'Qatar - Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel and CSV statements of QNB, Commercial Bank, Doha Bank, QIB, Dukhan Bank and '
               'other Qatari banks',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['qa'],
    'depends': ['om_account_bank_statement_import', 'l10n_qa', 'om_l10n_gcc_bank_statement'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_qa'],
    'images': ['static/description/banner.gif'],
}
