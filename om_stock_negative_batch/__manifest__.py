{
    'name': 'Negative Stock Control - Batch Transfers',
    'version': '18.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'Shows the missing products of all the transfers before a batch or wave transfer is validated',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_stock_negative', 'stock_picking_batch'],
    'data': [
        'views/stock_picking_batch_views.xml',
    ],
    'auto_install': True,
    'images': ['static/description/banner.png'],
}
