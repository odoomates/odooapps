{
    'name': 'Saudi Arabia - IFRS Financial Statements',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Statement of Financial Position, Profit or Loss and OCI, Cash Flows and Changes in Equity under '
               'IFRS as endorsed in Saudi Arabia, in English and Arabic, with drill-down, PDF and Excel',
    'description': 'IFRS financial statements for Saudi companies on top of the Saudi localization of Odoo: '
                   'Statement of Financial Position (current and non-current), Statement of Profit or Loss and '
                   'Other Comprehensive Income (expenses by nature or by function, zakat and income tax), '
                   'Statement of Cash Flows (indirect method) and Statement of Changes in Equity, with the '
                   'previous year, amounts in riyals, thousands or millions, labels in English and Arabic, the '
                   'mapping of the accounts of the Saudi chart of accounts with an editable mapping per company. '
                   'Built on the shared IFRS Financial Statements and GCC - Accounting Base modules: this module '
                   'places the accounts of the Saudi chart and gives the Saudi lines (zakat, the profit before zakat '
                   'and income tax, the transfer to the statutory reserve). The Saudi Arabia menus of Accounting.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['sa'],
    'depends': ['l10n_sa', 'om_l10n_gcc'],
    'data': [
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
