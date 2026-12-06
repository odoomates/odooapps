{
    'name': 'United Kingdom - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the UK modules of Odoo Mates in one install: VAT return and Making Tax Digital, Companies Act '
               'statements, CIS, UK bank statements and Bacs payment files',
    'description': 'Installs every UK accounting module of Odoo Mates together: the VAT return with the checks and '
                   'files of HMRC, its submission through Making Tax Digital with your own HMRC application, the '
                   'Companies Act financial statements, the Construction Industry Scheme, the import of UK bank '
                   'statements and Bacs Standard 18 payment files, on top of the UK localization of Odoo Community. '
                   'The modules are built on the shared tax return, bank table reader, batch payment and report '
                   'modules. Each module can also be installed on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['gb'],
    'depends': [
        'om_l10n_uk_reports',
        'om_l10n_uk_vat',
        'om_l10n_uk_mtd',
        'om_l10n_uk_cis',
        'om_l10n_uk_bank_statement',
        'om_l10n_uk_bacs',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
