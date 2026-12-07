{
    'name': 'Bahrain - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Bahraini accounting modules of Odoo Mates: the Bahraini localization of Odoo '
               'Community with Odoo Mates Accounting today; the VAT return, IFRS statements and bank statements '
               'planned',
    'description': 'Installs the Bahraini localization of Odoo Community (l10n_bh) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Bahraini modules of Odoo '
                   'Mates: the VAT return, IFRS statements and bank statements are planned and not available yet. '
                   'Tell us what your company needs first by commenting on the pull request on GitHub or writing '
                   'to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['bh'],
    'depends': [
        'l10n_bh',
        'om_l10n_gcc',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
