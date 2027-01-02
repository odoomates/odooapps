{
    'name': 'Canada - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Canadian accounting modules of Odoo Mates: the Canadian localization of Odoo '
               'Community with Odoo Mates Accounting today; GST/HST, PST and QST returns, CPA-005 payment files, '
               'T4A and T5018 slips and statements planned',
    'description': 'Installs the Canadian localization of Odoo Community (l10n_ca) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Canadian modules of Odoo '
                   'Mates: GST/HST, PST and QST returns, CPA-005 payment files, T4A and T5018 slips and statements '
                   'are planned and not available yet. Tell us what your company needs first by commenting on the '
                   'pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ca'],
    'depends': [
        'l10n_ca',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
