{
    'name': 'Barcode Scanning - Batch, Wave and Cluster Picking',
    'version': '18.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'Pick several orders in one walk in the barcode app: lines of a batch or a wave sorted by location, '
               'a box per order, progress and backorder per order',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_stock_barcode', 'stock_picking_batch'],
    'data': [
        'views/stock_picking_type_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_stock_barcode_batch/static/src/**/*',
        ],
    },
    'auto_install': True,
}
