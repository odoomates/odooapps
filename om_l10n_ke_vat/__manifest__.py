{
    'name': 'Kenya - VAT3 Return Sheets',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Monthly VAT3 return of Kenya from the books: boxes 1 to 26, credit brought forward, withholding VAT '
               'credits with their certificates, checks, iTax sales, purchases and withholding sheets (CSV), Excel '
               'and PDF',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ke'],
    'depends': ['l10n_ke', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'views/vat_return_views.xml',
        'report/vat_return_report.xml',
        'views/menu.xml',
    ],
}
