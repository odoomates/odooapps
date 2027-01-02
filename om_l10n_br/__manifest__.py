{
    'name': 'Brazil - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Brazilian accounting modules of Odoo Mates: the Brazilian localization of '
               'Odoo Community with Odoo Mates Accounting today; SPED exports, tax ledgers, DRE and balance sheet, '
               'CNAB bank files and boletos planned',
    'description': 'Installs the Brazilian localization of Odoo Community (l10n_br) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Brazilian modules of '
                   'Odoo Mates: SPED exports, tax ledgers, DRE and balance sheet, CNAB bank files and boletos are '
                   'planned and not available yet. Tell us what your company needs first by commenting on the pull '
                   'request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['br'],
    'depends': [
        'l10n_br',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
