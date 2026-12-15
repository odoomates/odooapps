{
    'name': 'Hungary - Accounting',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'The Hungarian accounting modules of Odoo Mates in one install: VAT return (form 65), recapitulative '
               'statement (A60), balance sheet and income statement, NAV Online Invoice check, local business tax, bank '
               'statements, tax depreciation and Intrastat',
    'description': 'Installs the Hungarian modules of Odoo Mates with the Hungarian localization of Odoo Community '
                   '(l10n_hu) and Odoo Mates Accounting (om_account_accountant): VAT return (form 65), recapitulative '
                   'statement (A60), balance sheet and income statement of the Accounting Act, NAV Online Invoice '
                   'check, local business tax, bank statements of OTP and CIB, tax depreciation and Intrastat. Each '
                   'module can also be installed alone. Nothing is sent to an authority.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['hu'],
    'depends': [
        'l10n_hu',
        'om_account_accountant',
        'om_l10n_hu_vat',
        'om_l10n_hu_a60',
        'om_l10n_hu_reports',
        'om_l10n_hu_nav_check',
        'om_l10n_hu_hipa',
        'om_l10n_hu_bank_statement',
        'om_l10n_hu_asset',
        'om_l10n_hu_intrastat',
    ],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
