{
    'name': 'Australia - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Australian accounting modules of Odoo Mates: the Australian localization of '
               'Odoo Community with Odoo Mates Accounting today; the BAS return, TPAR, ABA payment files, '
               'statements and tax depreciation planned',
    'description': 'Installs the Australian localization of Odoo Community (l10n_au) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Australian modules of '
                   'Odoo Mates: the BAS return, TPAR, ABA payment files, statements and tax depreciation are '
                   'planned and not available yet. Tell us what your company needs first by commenting on the pull '
                   'request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['au'],
    'depends': [
        'l10n_au',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
