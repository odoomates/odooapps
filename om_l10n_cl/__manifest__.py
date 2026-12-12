{
    'name': 'Chile - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the Chilean modules of Odoo Mates in one install: honorarios withholding and DJ 1879, F29 '
               'monthly records, purchase and sales register (RCV), Balance de 8 columnas and IFRS statements, tax '
               'depreciation, bank statement import',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['cl'],
    'depends': [
        'l10n_cl',
        'om_account_accountant',
        'om_l10n_cl_honorarios',
        'om_l10n_cl_f29',
        'om_l10n_cl_rcv',
        'om_l10n_cl_reports',
        'om_l10n_cl_asset',
        'om_l10n_cl_bank_statement',
    ],
    'data': [
        'views/menu.xml',
    ],
}
