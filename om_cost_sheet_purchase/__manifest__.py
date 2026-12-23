{
    'name': 'Cost Sheet for Purchase',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Purchase',
    'summary': 'Ask several suppliers for the prices of the materials and the subcontracting of a cost sheet, compare '
               'them and take the best one in the cost',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_cost_sheet', 'purchase'],
    'data': [
        'security/ir.access.csv',
        'wizard/om_cost_sheet_rfq_views.xml',
        'views/purchase_order_line_views.xml',
        'views/om_cost_sheet_views.xml',
    ],
    'images': ['static/description/banner.gif'],
    'auto_install': True,
}
