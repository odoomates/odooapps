{
    'name': 'Floor Plan View',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Floor plan view for any model: records as shapes on a plan image, colours with a legend, '
               'drag to place, move and resize, zoom and pan, filters, phones and tablets',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['web'],
    'data': [
        'security/ir.access.csv',
        'views/om_web_plan_views.xml',
    ],
    'assets': {
        'web.assets_backend_lazy': [
            'om_web_plan/static/src/**/*',
        ],
    },
}
