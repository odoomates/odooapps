{
    'name': 'Malaysia - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Malaysian accounting modules of Odoo Mates: the Malaysian localization of '
               'Odoo Community with Odoo Mates Accounting today; the SST-02 return, withholding tax, MFRS '
               'statements, capital allowances and bank files planned',
    'description': 'Installs the Malaysian localization of Odoo Community (l10n_my) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Malaysian modules of '
                   'Odoo Mates: the SST-02 return, withholding tax, MFRS statements, capital allowances and bank '
                   'files are planned and not available yet. Tell us what your company needs first by commenting '
                   'on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['my'],
    'depends': [
        'l10n_my',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
