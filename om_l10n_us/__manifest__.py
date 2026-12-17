{
    'name': 'USA - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the US accounting modules of Odoo Mates: the US localization of Odoo Community '
               'with Odoo Mates Accounting today; 1099 reporting, sales tax returns, NACHA ACH files, BAI2 '
               'statements and statements planned',
    'description': 'Installs the US localization of Odoo Community (l10n_us_account) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the US modules of Odoo '
                   'Mates: 1099 reporting, sales tax returns, NACHA ACH files, BAI2 statements and statements are '
                   'planned and not available yet. Tell us what your company needs first by commenting on the pull '
                   'request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['us'],
    'depends': [
        'l10n_us_account',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
