{
    'name': 'Portugal - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Portuguese accounting modules of Odoo Mates: the Portuguese localization of '
               'Odoo Community with Odoo Mates Accounting today; the SAF-T (PT) accounting file, VAT return '
               'records, SNC statements and withholding planned',
    'description': 'Installs the Portuguese localization of Odoo Community (l10n_pt) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Portuguese modules of '
                   'Odoo Mates: the SAF-T (PT) accounting file, VAT return records, SNC statements and withholding '
                   'are planned and not available yet. Tell us what your company needs first by commenting on the '
                   'pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['pt'],
    'depends': [
        'l10n_pt',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
