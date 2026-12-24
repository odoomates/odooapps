{
    'name': 'Order Board for Point of Sale',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'The customer screen of a fast food counter: order numbers in Preparing and Ready, a chime and a '
               'voice when an order is ready, one tap when it is collected, with images, videos and YouTube',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_pos_kitchen', 'om_screen_media'],
    'data': [
        'security/ir.access.csv',
        'views/om_pos_order_board_media_views.xml',
        'views/om_pos_order_board_views.xml',
        'views/om_pos_order_board_menus.xml',
        'views/om_pos_order_board_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_pos_order_board/static/src/counter/**/*',
        ],
        'web.assets_frontend': [
            'om_pos_order_board/static/src/display/**/*',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'images': ['static/description/banner.gif'],
}
