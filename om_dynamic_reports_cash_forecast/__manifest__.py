{
    'name': 'Dynamic Accounting Reports - Cash Forecast',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Cash Forecast on screen in the dynamic accounting reports: opening balance, receipts, payments and '
               'closing balance by week or month, down to the documents',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_dynamic_reports', 'om_account_cash_forecast'],
    'data': [
        'views/menu.xml',
    ],
    'auto_install': True,
}
