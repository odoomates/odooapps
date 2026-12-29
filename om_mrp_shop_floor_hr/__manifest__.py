{
    'name': 'Shop Floor - Operators',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Operators sign in on the shop floor screen with their badge or PIN: several on one '
               'tablet or one order, the time of each employee on the work orders',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_mrp_shop_floor', 'hr'],
    'data': [
        'views/mrp_workcenter_views.xml',
        'views/mrp_workcenter_productivity_views.xml',
        'views/mrp_workorder_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_mrp_shop_floor_hr/static/src/**/*',
        ],
    },
    'auto_install': True,
    'images': ['static/description/banner.png'],
}
