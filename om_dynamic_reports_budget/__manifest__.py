{
    'name': 'Dynamic Accounting Reports - Budgets',
    'version': '20.0.1.1.3',
    'category': 'Accounting/Accounting',
    'summary': 'Budget report on screen and budget columns in the dynamic Profit and Loss, from Budget '
               'Management',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_dynamic_reports', 'om_account_budget'],
    'data': [
        'views/menu.xml',
    ],
    'images': ['static/description/banner.gif'],
    'installable': True,
    'auto_install': True,
    'application': False,
}
