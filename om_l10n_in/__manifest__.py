{
    'name': 'India - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the Indian modules of Odoo Mates in one install: GSTR-1, GSTR-3B, GSTR-2B reconciliation, TDS '
               'and TCS, Schedule III statements, income-tax depreciation, MSME, bank statements and CTS-2010 cheques',
    'description': 'Installs every Indian accounting module of Odoo Mates together: the GSTR-1 and GSTR-3B returns, '
                   'the GSTR-2B reconciliation, TDS and TCS compliance, the Schedule III financial statements, the '
                   'income-tax depreciation by block of assets, MSME payments and section 43B(h), the import of '
                   'Indian bank statements and CTS-2010 cheque printing. Each module can also be installed on its '
                   'own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': [
        'om_l10n_in_reports',
        'om_l10n_in_gstr1',
        'om_l10n_in_gstr3b',
        'om_l10n_in_gstr2b',
        'om_l10n_in_tds',
        'om_l10n_in_asset',
        'om_l10n_in_msme',
        'om_l10n_in_bank_statement',
        'om_l10n_in_check_printing',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
