{
    'name': 'Hungary - VAT Return (65)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian VAT return (form 65) from the journal items: monthly, quarterly or yearly, the lines of the '
               'form in thousand HUF, credit carried forward, refund request, self-revision, purchase invoices per '
               'supplier (2665M), checks, PDF and Excel',
    'description': 'The Hungarian VAT return (form 65) per month, quarter or year: the lines of the 2026 form read '
                   'from the taxes of the Hungarian localization in thousand HUF, the settlement of lines 82 to 86 '
                   'with the claim carried forward and the refund request, self-revisions with the change of the '
                   'liability, the purchase invoices per supplier of the summary reports (2665M), the due date moved '
                   'to the next working day, figures changed by hand and adjustments kept next to the books, checks '
                   'before filing, a PDF and an Excel file to fill in the form of NAV, and the Tax Closing that '
                   'locks the period. Built on the shared Tax Returns module.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['l10n_hu', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'report/vat_report.xml',
        'views/account_tax_views.xml',
        'views/vat_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
