{
    'name': 'Oman - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Omani accounting modules of Odoo Mates: the Omani localization of Odoo '
               'Community with Odoo Mates Accounting today; the VAT return, IFRS statements, withholding tax and '
               'bank statements planned',
    'description': 'Installs the Omani localization of Odoo Community (l10n_om) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Omani modules of Odoo '
                   'Mates: the VAT return, IFRS statements, withholding tax and bank statements are planned and '
                   'not available yet. Tell us what your company needs first by commenting on the pull request on '
                   'GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['om'],
    'depends': [
        'l10n_om',
        'om_l10n_gcc',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
