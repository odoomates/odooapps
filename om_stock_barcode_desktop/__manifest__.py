{
    'name': 'Warehouse Desk - Product Grid for Inventory',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'A desktop screen for the warehouse: products with photo, on hand, reserved and free stock, quick '
               'transfers, receipts and deliveries, many transfers validated at once, the work of the day',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_stock_barcode'],
    'data': [
        'views/om_stock_barcode_desktop_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_stock_barcode_desktop/static/src/**/*',
        ],
    },
}
