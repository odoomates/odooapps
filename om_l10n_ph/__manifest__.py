{
    'name': 'Philippines - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Philippine accounting modules of Odoo Mates: the Philippine localization of '
               'Odoo Community with Odoo Mates Accounting today; BIR 2307 certificates, SAWT / QAP and SLSP files, '
               'PFRS statements and books of accounts planned',
    'description': 'Installs the Philippine localization of Odoo Community (l10n_ph) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Philippine modules of '
                   'Odoo Mates: BIR 2307 certificates, SAWT / QAP and SLSP files, PFRS statements and books of '
                   'accounts are planned and not available yet. Tell us what your company needs first by '
                   'commenting on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ph'],
    'depends': [
        'l10n_ph',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
