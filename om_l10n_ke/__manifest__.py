{
    'name': 'Kenya - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the Kenyan modules of Odoo Mates in one install: M-Pesa and bank statements, VAT3 return '
               'sheets for iTax, income tax withholding, IFRS financial statements and capital allowances',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ke'],
    'depends': [
        'l10n_ke',
        'om_account_accountant',
        'om_l10n_ke_bank_statement',
        'om_l10n_ke_vat',
        'om_l10n_ke_wht',
        'om_l10n_ke_reports',
        'om_l10n_ke_asset',
    ],
}
