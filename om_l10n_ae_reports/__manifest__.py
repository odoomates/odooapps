{
    'name': 'UAE - IFRS Financial Statements',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Statement of Financial Position, Profit or Loss and OCI (by nature or by function), Cash Flows '
               'and Changes in Equity under IFRS for UAE companies, in AED, thousands or millions, with '
               'drill-down, PDF and Excel',
    'description': 'IFRS financial statements for companies in the United Arab Emirates: the Statement of '
                   'Financial Position (IAS 1, current and non-current), the Statement of Profit or Loss and Other '
                   'Comprehensive Income with the expenses by nature or by function, the Statement of Cash Flows '
                   '(IAS 7, indirect method) and the Statement of Changes in Equity, with the previous year, from '
                   'the accounts of the UAE chart of accounts, an editable mapping per company and a check of the '
                   'unmapped accounts. English and Arabic labels. Built on the shared IFRS Financial Statements and '
                   'GCC - Accounting Base modules: this module places the accounts of the UAE chart. The UAE menus '
                   'of Accounting.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ae'],
    'depends': ['l10n_ae', 'om_l10n_gcc'],
    'data': [
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
