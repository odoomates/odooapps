{
    'name': 'Negative Stock Control - Point of Sale',
    'version': '18.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Stock on hand on the product cards of the Point of Sale, and a warning or a block when an '
               'order takes more than the stock: policy per POS, manager PIN override, kits, open orders '
               'counted, never blocks offline or at session closing',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_stock_negative', 'point_of_sale'],
    'data': [
        'views/pos_order_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'om_pos_stock_negative/static/src/**/*',
        ],
    },
    'auto_install': True,
    'images': ['static/description/banner.png'],
}
