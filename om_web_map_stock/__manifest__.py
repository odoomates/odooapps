{
    'name': 'Map View - Inventory',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Deliveries on a map: delivery addresses as numbered stops in the order of the scheduled date, '
               'route between them',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_map', 'stock'],
    'data': [
        'views/stock_picking_views.xml',
    ],
    'auto_install': True,
}
