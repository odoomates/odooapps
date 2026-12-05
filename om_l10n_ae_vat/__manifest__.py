{
    'name': 'UAE - VAT 201 Return',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'UAE VAT 201 return from the VAT201 tax report of the UAE localization: boxes 1 to 14 with '
               'adjustments, tax period stagger, checks before filing, filed returns locked with the tax closing, '
               'Excel and PDF working papers and the FTA Audit File',
    'description': 'The VAT 201 return of the United Arab Emirates per company and tax period (monthly or '
                   'quarterly, following the stagger given by the FTA): the figures of the VAT201 tax report of the '
                   'UAE localization with drill-down to the journal items, the adjustments of boxes 1, 7 and 9 with '
                   'their reason, checks of the documents of the period (TRN, emirate, reverse charge, imports, '
                   'credit notes), draft and filed with the FTA reference, Excel and PDF of the return for the entry '
                   'on EmaraTax, and the FTA Audit File (FAF) for a tax audit. Built on the shared Tax Returns and '
                   'GCC - Accounting Base modules: this module adds the UAE boxes, checks and files.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ae'],
    'depends': ['om_l10n_ae_reports', 'om_l10n_gcc'],
    'data': [
        'security/ir.access.csv',
        'views/vat_return_views.xml',
        'views/account_report_external_value_views.xml',
        'views/res_partner_views.xml',
        'wizard/faf_wizard_views.xml',
        'report/vat_return_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
