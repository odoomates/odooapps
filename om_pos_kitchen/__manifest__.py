{
    'name': 'Kitchen Screen for Point of Sale',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Kitchen, bar and counter screens for the Point of Sale: a card per order, stages with one tap, '
               'live changes and cancellations, works without connection, keyboard and bump bar, speed per day',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['point_of_sale'],
    'data': [
        'security/om_pos_kitchen_groups.xml',
        'security/ir.access.csv',
        'views/om_pos_kitchen_screen_views.xml',
        'views/om_pos_kitchen_report_views.xml',
        'views/om_pos_kitchen_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_pos_kitchen/static/src/kitchen/**/*',
        ],
        'point_of_sale._assets_pos': [
            'om_pos_kitchen/static/src/app/**/*',
        ],
    },
    'application': True,
    'images': ['static/description/banner.png'],
}
