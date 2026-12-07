{
    'name': 'Italy - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Italian accounting modules of Odoo Mates: the Italian localization of Odoo '
               'Community with Odoo Mates Accounting today; VAT settlements, the LIPE and Esterometro data, '
               'Bilancio CEE statements, withholding certificates and bank files planned',
    'description': 'Installs the Italian localization of Odoo Community (l10n_it) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Italian modules of Odoo '
                   'Mates: VAT settlements, the LIPE and Esterometro data, Bilancio CEE statements, withholding '
                   'certificates and bank files are planned and not available yet. Tell us what your company needs '
                   'first by commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['it'],
    'depends': [
        'l10n_it',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
