{
    'name': 'Chile - Bank Statement Import',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import the Excel cartola of Banco BICE and the Excel or CSV statements of other Chilean banks, '
               'without a file map',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['cl'],
    'depends': ['om_account_bank_statement_import', 'l10n_cl'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_cl'],
    'images': ['static/description/banner.gif'],
}
