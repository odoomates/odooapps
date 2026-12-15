{
    'name': 'Hungary - VAT Return (65)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian VAT return (form 65) from the journal items: monthly, quarterly or yearly, the lines of the '
               'form in thousand HUF, credit carried forward, refund request, self-revision, purchase invoices per '
               'supplier (2665M), checks, PDF and Excel',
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
}
