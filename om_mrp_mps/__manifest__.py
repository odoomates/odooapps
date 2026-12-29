{
    'name': 'Material Plan (MPS / MRP)',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Plan production and purchases by day, week or month: forecast and confirmed demand, stock, what is '
               'on order and suggested orders through all levels of the bills of materials, master production '
               'schedule, material requirements planning, safety stock, late needs',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['mrp'],
    'data': [
        'security/ir.access.csv',
        'views/om_mps_item_views.xml',
        'views/om_mps_forecast_views.xml',
        'views/om_mps_order_views.xml',
        'views/res_config_settings_views.xml',
        'views/om_mrp_mps_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_mrp_mps/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
}
