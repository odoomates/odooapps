{
    'name': 'Map View',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Map view for any model with a customer or address: pins on OpenStreetMap, grouped colours, '
               'visit order and routes, side list, locate missing addresses in the background',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['web', 'base_geolocalize'],
    'data': [
        'data/ir_cron_data.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/res_partner_demo.xml',
    ],
    'assets': {
        'web.assets_backend_lazy': [
            'om_web_map/static/src/**/*',
        ],
    },
}
