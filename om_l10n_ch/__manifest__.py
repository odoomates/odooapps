{
    'name': 'Switzerland - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Swiss accounting modules of Odoo Mates: the Swiss localization of Odoo '
               'Community with Odoo Mates Accounting today; VAT returns with the eCH-0217 file, CO statements, '
               'Swiss payment files and camt statements planned',
    'description': 'Installs the Swiss localization of Odoo Community (l10n_ch) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Swiss modules of Odoo '
                   'Mates: VAT returns with the eCH-0217 file, CO statements, Swiss payment files and camt '
                   'statements are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ch'],
    'depends': [
        'l10n_ch',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
