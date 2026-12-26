{
    'name': 'Poland - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Polish accounting modules of Odoo Mates: the Polish localization of Odoo '
               'Community with Odoo Mates Accounting today; the JPK_V7 and JPK_KR files, statements, Elixir '
               'payment files and bank statements planned',
    'description': 'Installs the Polish localization of Odoo Community (l10n_pl) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Polish modules of Odoo '
                   'Mates: the JPK_V7 and JPK_KR files, statements, Elixir payment files and bank statements are '
                   'planned and not available yet. Tell us what your company needs first by commenting on the pull '
                   'request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['pl'],
    'depends': [
        'l10n_pl',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
