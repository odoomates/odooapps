{
    'name': 'Vietnam - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Vietnamese accounting modules of Odoo Mates: the Vietnamese localization of '
               'Odoo Community with Odoo Mates Accounting today; VAT return records, Vietnamese statements and '
               'accounting books, CIT working papers and bank statements planned',
    'description': 'Installs the Vietnamese localization of Odoo Community (l10n_vn) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Vietnamese modules of '
                   'Odoo Mates: VAT return records, Vietnamese statements and accounting books, CIT working papers '
                   'and bank statements are planned and not available yet. Tell us what your company needs first '
                   'by commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['vn'],
    'depends': [
        'l10n_vn',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
