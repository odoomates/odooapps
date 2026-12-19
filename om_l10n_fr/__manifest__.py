{
    'name': 'France - Accounting',
    'version': '20.0.1.0.2',
    'category': 'Accounting/Localizations',
    'summary': 'All the French modules of Odoo Mates in one install: Bilan, Compte de résultat, CA3 and its return '
               'checks, FEC import, export and validation, amortissement dérogatoire, DAS2, EMEBI and VAT summary '
               'statement (Intrastat)',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': [
        'om_account_accountant',
        'om_l10n_fr_reports',
        'om_l10n_fr_tax_return',
        'om_l10n_fr_fec',
        'om_l10n_fr_asset',
        'om_l10n_fr_das2',
        'om_l10n_fr_intrastat',
        'om_account_bank_statement_import_cfonb',
    ],
}
