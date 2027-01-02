{
    'name': 'Advanced Stock Reservation - Website',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'The web shop does not offer the stock kept back for other sales teams or operations: the available '
               'quantity, the sold out products and the cart follow. An option per website',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_stock_reservation_sale', 'website_sale_stock'],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'auto_install': True,
}
