{
    'name': 'Cost Sheet for Projects',
    'version': '20.0.1.0.0',
    'category': 'Services/Project',
    'summary': 'Job costing: the estimate of the cost sheets against the actual cost of the project, by kind of cost, '
               'from the bills, timesheets, expenses, stock and purchase orders',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_cost_sheet', 'project_account'],
    'data': [
        'security/ir.access.csv',
        'report/om_cost_sheet_actual_views.xml',
        'views/account_analytic_line_views.xml',
        'views/om_cost_sheet_views.xml',
        'views/project_project_views.xml',
    ],
    'images': ['static/description/banner.gif'],
    'auto_install': True,
}
