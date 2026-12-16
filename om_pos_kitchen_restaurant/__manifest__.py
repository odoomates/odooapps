{
    'name': 'Kitchen Screen - Restaurant',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Tables, guests and courses on the kitchen screen, and the dishes that are ready on the floor plan',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_pos_kitchen', 'pos_restaurant'],
    'assets': {
        'web.assets_backend': [
            'om_pos_kitchen_restaurant/static/src/kitchen/**/*',
        ],
        'point_of_sale._assets_pos': [
            'om_pos_kitchen_restaurant/static/src/app/**/*',
        ],
    },
    'auto_install': True,
    'images': ['static/description/banner.png'],
}
