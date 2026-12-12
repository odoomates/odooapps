{
    'name': 'Sales Commissions - Point of Sale',
    'version': '20.0.1.0.0',
    'category': 'Sales/Commissions',
    'summary': 'Commissions on Point of Sale orders: the cashier employee earns the commission, refunds taken '
               'back, margin from the cost of the order lines, invoiced orders counted once',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_sale_commission', 'point_of_sale', 'pos_sale', 'pos_sale_margin'],
    'data': [
        'views/commission_plan_views.xml',
        'views/commission_line_views.xml',
    ],
    'auto_install': True,
}
