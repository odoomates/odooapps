{
    'name': 'IFRS Financial Statements',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Statement of Financial Position, Profit or Loss and OCI (by nature or by function), Cash Flows '
               'and Changes in Equity under IFRS or IFRS for SMEs, with the previous year, drill-down, PDF and '
               'Excel',
    'description': 'The four IFRS financial statements for any company: the Statement of Financial Position '
                   '(IAS 1, current and non-current), the Statement of Profit or Loss and Other Comprehensive '
                   'Income with the expenses by nature or by function, the Statement of Cash Flows (IAS 7, indirect '
                   'method) and the Statement of Changes in Equity, with the previous year, from every chart of '
                   'accounts: accounts placed by their type, an editable mapping per company and a check of the '
                   'unmapped accounts. Labels in the language of the user or in English and a second language. '
                   'Country modules add the accounts of their chart of accounts.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_dynamic_reports'],
    'data': [
        'security/ir.access.csv',
        'views/account_map_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
