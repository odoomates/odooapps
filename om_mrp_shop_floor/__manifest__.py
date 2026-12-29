{
    'name': 'Shop Floor for Manufacturing',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Tablet screen for the operators of each work centre: start, pause and finish work orders, '
               'quantities with backorders, components with lots and serial numbers, scrap, step by step '
               'instructions, blocking of the work centre, barcode scanning and labels',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['mrp', 'barcodes'],
    'data': [
        'security/ir.access.csv',
        'views/om_mrp_shop_floor_menus.xml',
        'views/mrp_routing_views.xml',
        'views/mrp_workorder_views.xml',
        'views/mrp_workcenter_views.xml',
    ],
    'demo': [
        'demo/om_mrp_shop_floor_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_mrp_shop_floor/static/src/**/*',
        ],
    },
    'application': True,
    'images': ['static/description/banner.png'],
}
