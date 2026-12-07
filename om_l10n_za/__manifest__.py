{
    'name': 'South Africa - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the South African accounting modules of Odoo Mates: the South African '
               'localization of Odoo Community with Odoo Mates Accounting today; the VAT201 return, ACB payment '
               'files, statements, tax allowances and dividends tax planned',
    'description': 'Installs the South African localization of Odoo Community (l10n_za) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the South African modules of '
                   'Odoo Mates: the VAT201 return, ACB payment files, statements, tax allowances and dividends tax '
                   'are planned and not available yet. Tell us what your company needs first by commenting on the '
                   'pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['za'],
    'depends': [
        'l10n_za',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
