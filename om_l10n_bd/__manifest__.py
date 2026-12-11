{
    'name': 'Bangladesh - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Bangladeshi accounting modules of Odoo Mates: the Bangladeshi localization '
               'of Odoo Community with Odoo Mates Accounting today; the Mushak 9.1 VAT return, Mushak registers '
               'and invoices, IFRS statements, TDS and VDS withholding and bank statements planned',
    'description': 'Installs the Bangladeshi localization of Odoo Community (l10n_bd) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Bangladeshi modules of '
                   'Odoo Mates: the Mushak 9.1 VAT return, Mushak registers and invoices, IFRS statements, TDS and '
                   'VDS withholding and bank statements are planned and not available yet. Tell us what your '
                   'company needs first by commenting on the pull request on GitHub or writing to '
                   'odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['bd'],
    'depends': [
        'l10n_bd',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
