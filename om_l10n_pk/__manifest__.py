{
    'name': 'Pakistan - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the Pakistani modules of Odoo Mates in one install: sales tax return, income tax withholding, '
               'IFRS financial statements, tax depreciation of the Third Schedule and Pakistani bank statements',
    'description': 'Installs every Pakistani accounting module of Odoo Mates together: the monthly sales tax return '
                   'of the FBR with the Eleventh Schedule withholding taxes, the income tax withholding of the '
                   'Income Tax Ordinance with the ATL rates, the CPR register and the section 165 statement, the '
                   'IFRS financial statements with the Pakistani labels, the tax depreciation of the Third Schedule '
                   'and the import of the statements of the Pakistani banks, on top of the Pakistani localization '
                   'of Odoo Community. The modules are built on the shared tax return, IFRS statement, asset and '
                   'bank table reader modules. Each module can also be installed on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['pk'],
    'depends': [
        'om_l10n_pk_sales_tax',
        'om_l10n_pk_wht',
        'om_l10n_pk_reports',
        'om_l10n_pk_asset',
        'om_l10n_pk_bank_statement',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
