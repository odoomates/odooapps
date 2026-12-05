{
    'name': 'France - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'All the French modules of Odoo Mates in one install: Bilan, Compte de résultat and CA3, FEC import, '
               'export and validation, amortissement dérogatoire, DAS2 and DEB (Intrastat)',
    'description': 'Installs every French accounting module of Odoo Mates together: the French financial statements '
                   '(Bilan, Compte de résultat, CA3), the FEC tools, the derogatory depreciation of assets, the DAS2 '
                   'declaration and the DEB (statistical survey and VAT summary statement). Each module can also be '
                   'installed on its own.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': [
        'om_l10n_fr_reports',
        'om_l10n_fr_fec',
        'om_l10n_fr_asset',
        'om_l10n_fr_das2',
        'om_l10n_fr_intrastat',
        'om_account_bank_statement_import_cfonb',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
