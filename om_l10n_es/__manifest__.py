{
    'name': 'Spain - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Spanish accounting modules of Odoo Mates: the Spanish localization of Odoo '
               'Community with Odoo Mates Accounting today; the 347 and 349 declarations, PGC annual accounts, the '
               '190 and 180 summaries and bank files planned',
    'description': 'Installs the Spanish localization of Odoo Community (l10n_es) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Spanish modules of Odoo '
                   'Mates: the 347 and 349 declarations, PGC annual accounts, the 190 and 180 summaries and bank '
                   'files are planned and not available yet. Tell us what your company needs first by commenting '
                   'on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['es'],
    'depends': [
        'l10n_es',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
