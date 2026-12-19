{
    'name': 'Floor Plan View - Inventory',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Warehouse floor plans: bins and locations on the layout of the warehouse, coloured by fill '
               'or location type, products and quantities in the popover',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_plan', 'stock'],
    'data': [
        'security/ir.access.csv',
        'views/stock_location_views.xml',
    ],
    'demo': [
        'demo/stock_plan_demo.xml',
    ],
    'auto_install': True,
}
