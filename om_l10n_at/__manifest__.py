{
    'name': 'Austria - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Austrian accounting modules of Odoo Mates: the Austrian localization of Odoo '
               'Community with Odoo Mates Accounting today; the UVA and ZM files for FinanzOnline, UGB statements, '
               'bank statements and tax depreciation planned',
    'description': 'Installs the Austrian localization of Odoo Community (l10n_at) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Austrian modules of Odoo '
                   'Mates: the UVA and ZM files for FinanzOnline, UGB statements, bank statements and tax '
                   'depreciation are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['at'],
    'depends': [
        'l10n_at',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
