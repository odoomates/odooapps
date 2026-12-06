{
    'name': 'Germany - VAT Advance Return (UStVA)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'German VAT advance return (Umsatzsteuer-Voranmeldung) on the 2026 form from the German tax report, '
               'monthly or quarterly, with the permanent extension and the special advance payment, checks, PDF and '
               'Excel for manual entry',
    'description': 'The Umsatzsteuer-Voranmeldung of Germany per month or quarter: every Kennzahl of the form USt 1 '
                   'A 2026 read from the tax grids of the German localization (bases in whole euros, tax with '
                   'cents), the totals of rows 37, 45, 48 and Kz 83, the header fields (Kz 10, 22, 26, 29, 70, '
                   '500), the due date with the permanent extension (Dauerfristverlängerung), the special advance '
                   'payment (Sondervorauszahlung, one eleventh of the previous year) deducted in December, figures '
                   'changed by hand and adjustments kept next to the books, checks before filing, a PDF and an Excel '
                   'file to type the return in by hand, and the Tax Closing that locks the period once the '
                   'return is filed. Built on the shared Tax Returns module.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['de'],
    'depends': ['l10n_de', 'om_account_tax_return', 'om_l10n_de_reports'],
    'data': [
        'security/ir.access.csv',
        'report/ustva_report.xml',
        'views/ustva_views.xml',
        'views/special_prepayment_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
