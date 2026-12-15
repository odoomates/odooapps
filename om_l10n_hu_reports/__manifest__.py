{
    'name': 'Hungary - Balance Sheet and Income Statement',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Hungarian balance sheet (version A) and income statement (total cost method) of the Accounting Act, '
               'annual and simplified annual report, every account on its line, with the previous year, PDF and Excel',
    'description': 'The statements of the Hungarian Accounting Act (Act C of 2000) on the dynamic reports: the balance '
                   'sheet of annex 1, version A, and the income statement of annex 2 (total cost method), for the '
                   'annual report with every item or the simplified annual report with the letters and the Roman '
                   'items, with the previous year. Every account of the Hungarian chart of accounts lands on one '
                   'line; customers in credit, suppliers in debit, overdrafts and VAT show on the right side of the '
                   'balance sheet. Each line unfolds into its accounts and journal items, PDF and Excel.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['hu'],
    'depends': ['om_l10n_hu_vat', 'om_dynamic_reports'],
    'data': [
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
