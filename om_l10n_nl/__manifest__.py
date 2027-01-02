{
    'name': 'Netherlands - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Dutch accounting modules of Odoo Mates: the Dutch localization of Odoo '
               'Community with Odoo Mates Accounting today; the VAT return, ICP declaration, XAF audit file, '
               'annual accounts and RGS codes planned',
    'description': 'Installs the Dutch localization of Odoo Community (l10n_nl) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Dutch modules of Odoo '
                   'Mates: the VAT return, ICP declaration, XAF audit file, annual accounts and RGS codes are '
                   'planned and not available yet. Tell us what your company needs first by commenting on the pull '
                   'request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['nl'],
    'depends': [
        'l10n_nl',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
