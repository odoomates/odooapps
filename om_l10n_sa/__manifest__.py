{
    'name': 'Saudi Arabia - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the Saudi modules of Odoo Mates in one install: IFRS financial statements, VAT return, zakat, '
               'withholding tax and Saudi bank statements',
    'description': 'Installs every Saudi accounting module of Odoo Mates together: the IFRS financial statements, '
                   'the VAT return in the current ZATCA layout, the zakat working paper, the withholding tax '
                   'returns and certificates, and the import of Saudi bank statements. Each module can also be '
                   'installed on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['sa'],
    'depends': [
        'om_l10n_sa_reports',
        'om_l10n_sa_vat',
        'om_l10n_sa_zakat',
        'om_l10n_sa_wht',
        'om_l10n_sa_bank_statement',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
