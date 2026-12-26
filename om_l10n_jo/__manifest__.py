{
    'name': 'Jordan - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Starting point of the Jordanian accounting modules of Odoo Mates: the Jordanian localization of '
               'Odoo Community with Odoo Mates Accounting today; GST return records, IFRS statements, income tax '
               'withholding, bank statements and cheques planned',
    'description': 'Installs the Jordanian localization of Odoo Community (l10n_jo) together with Odoo Mates '
                   'Accounting (om_account_accountant). This is the starting point of the Jordanian modules of '
                   'Odoo Mates: GST return records, IFRS statements, income tax withholding, bank statements and '
                   'cheques are planned and not available yet. Tell us what your company needs first by commenting '
                   'on the pull request on GitHub or writing to odoomates@gmail.com.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['jo'],
    'depends': [
        'l10n_jo',
        'om_account_accountant',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
