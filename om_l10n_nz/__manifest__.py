{
    'name': 'New Zealand - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the New Zealand accounting modules of Odoo Mates: the New Zealand localization '
               'of Odoo Community with Odoo Mates Accounting today; the GST return, direct credit files, schedular '
               'payments, statements and bank statements planned',
    'description': 'Installs the New Zealand localization of Odoo Community (l10n_nz) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the New Zealand modules of '
                   'Odoo Mates: the GST return, direct credit files, schedular payments, statements and bank '
                   'statements are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['nz'],
    'depends': [
        'l10n_nz',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
