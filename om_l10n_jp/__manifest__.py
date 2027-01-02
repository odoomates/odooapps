{
    'name': 'Japan - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Japanese accounting modules of Odoo Mates: the Japanese localization of Odoo '
               'Community with Odoo Mates Accounting today; consumption tax return records, qualified invoice '
               'checks, Japanese GAAP statements, withholding, tax depreciation and bank files planned',
    'description': 'Installs the Japanese localization of Odoo Community (l10n_jp) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Japanese modules of Odoo '
                   'Mates: consumption tax return records, qualified invoice checks, Japanese GAAP statements, '
                   'withholding, tax depreciation and bank files are planned and not available yet. Tell us what '
                   'your company needs first by commenting on the pull request on GitHub or writing to '
                   'odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['jp'],
    'depends': [
        'l10n_jp',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
