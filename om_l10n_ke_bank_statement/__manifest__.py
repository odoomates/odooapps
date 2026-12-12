{
    'name': 'Kenya - Bank and M-Pesa Statements',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Import M-Pesa business statements (CSV, Excel) without duplicates, matched to open invoices by '
               'their Paybill account, and the statements of the Kenyan banks',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'license': 'LGPL-3',
    'support': 'odoomates@gmail.com',
    'countries': ['ke'],
    'depends': ['om_account_bank_statement_import', 'l10n_ke'],
    'data': [
        'views/account_statement_import_views.xml',
    ],
    'auto_install': ['om_account_bank_statement_import', 'l10n_ke'],
    'images': ['static/description/banner.gif'],
}
