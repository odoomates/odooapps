{
    'name': 'UAE - Accounting',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'All the UAE modules of Odoo Mates in one install: IFRS financial statements, VAT 201 return, '
               'corporate tax return, UAE bank statements, with the PINT AE e-invoicing of Odoo Community',
    'description': 'Installs every UAE accounting module of Odoo Mates together: the IFRS financial statements, '
                   'the VAT 201 return with the FTA Audit File, the corporate tax return working paper and the '
                   'import of UAE bank statements, with the PINT AE e-invoicing of Odoo Community (United Arab '
                   'Emirates - UBL PINT). The modules are built on the shared IFRS statements, tax returns, bank '
                   'table reader and GCC - Accounting Base modules. Each module can also be installed on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ae'],
    'depends': [
        'om_l10n_gcc',
        'om_l10n_ae_reports',
        'om_l10n_ae_vat',
        'om_l10n_ae_corporate_tax',
        'om_l10n_ae_bank_statement',
        'l10n_ae_ubl_pint',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
