{
    'name': 'Colombia - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Colombian accounting modules of Odoo Mates: the Colombian localization of '
               'Odoo Community with Odoo Mates Accounting today; información exógena, withholding certificates, '
               'NIIF statements, VAT return records and bank files planned',
    'description': 'Installs the Colombian localization of Odoo Community (l10n_co) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Colombian modules of '
                   'Odoo Mates: información exógena, withholding certificates, NIIF statements, VAT return records '
                   'and bank files are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['co'],
    'depends': [
        'l10n_co',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
