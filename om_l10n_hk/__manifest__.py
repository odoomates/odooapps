{
    'name': 'Hong Kong - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Hong Kong accounting modules of Odoo Mates: the Hong Kong localization of '
               'Odoo Community with Odoo Mates Accounting today; the profits tax computation (BIR51 / BIR52), '
               'HKFRS statements with iXBRL, depreciation allowances, MPF and bank files planned',
    'description': 'Installs the Hong Kong localization of Odoo Community (l10n_hk) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Hong Kong modules of '
                   'Odoo Mates: the profits tax computation (BIR51 / BIR52), HKFRS statements with iXBRL, '
                   'depreciation allowances, MPF and bank files are planned and not available yet. Tell us what '
                   'your company needs first by commenting on the pull request on GitHub or writing to '
                   'odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['hk'],
    'depends': [
        'l10n_hk',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
