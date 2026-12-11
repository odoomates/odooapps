{
    'name': 'Singapore - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Singapore accounting modules of Odoo Mates: the Singapore localization of '
               'Odoo Community with Odoo Mates Accounting today; GST F5 return records, the IRAS Audit File, SFRS '
               'statements, GIRO files and capital allowances planned',
    'description': 'Installs the Singapore localization of Odoo Community (l10n_sg) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Singapore modules of '
                   'Odoo Mates: GST F5 return records, the IRAS Audit File, SFRS statements, GIRO files and '
                   'capital allowances are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['sg'],
    'depends': [
        'l10n_sg',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
