{
    'name': 'Morocco - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Moroccan accounting modules of Odoo Mates: the Moroccan localization of Odoo '
               'Community with Odoo Mates Accounting today; the VAT return with the deductions statement, CGNC '
               'statements, the liasse fiscale and bank files planned',
    'description': 'Installs the Moroccan localization of Odoo Community (l10n_ma) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Moroccan modules of Odoo '
                   'Mates: the VAT return with the deductions statement, CGNC statements, the liasse fiscale and '
                   'bank files are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ma'],
    'depends': [
        'l10n_ma',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
