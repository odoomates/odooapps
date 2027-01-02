{
    'name': 'Turkey - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Turkish accounting modules of Odoo Mates: the Turkish localization of Odoo '
               'Community with Odoo Mates Accounting today; KDV returns, statements, withholding and bank files '
               'planned',
    'description': 'Installs the Turkish localization of Odoo Community (l10n_tr) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Turkish modules of Odoo '
                   'Mates: KDV returns, statements, withholding and bank files are planned and not available yet. '
                   'Tell us what your company needs first by commenting on the pull request on GitHub or writing '
                   'to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['tr'],
    'depends': [
        'l10n_tr',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
