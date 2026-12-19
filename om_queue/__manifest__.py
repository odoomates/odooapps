{
    'name': 'Queue Management and Token Display',
    'version': '20.0.1.0.0',
    'category': 'Services',
    'summary': 'Tokens for clinics, banks, service desks, pharmacies and pickup counters: issue and print a ticket, '
               'call the next one from a counter, show "now serving" on a TV with a chime and a voice',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['mail', 'web'],
    'data': [
        'security/om_queue_groups.xml',
        'security/ir.access.csv',
        'report/om_queue_token_report.xml',
        'views/om_queue_token_views.xml',
        'views/om_queue_service_views.xml',
        'views/om_queue_counter_views.xml',
        'views/om_queue_views.xml',
        'views/om_queue_menus.xml',
        'views/om_queue_display_templates.xml',
    ],
    'demo': [
        'demo/om_queue_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_queue/static/src/sounds.js',
            'om_queue/static/src/backend/**/*',
        ],
        'web.assets_frontend': [
            'om_queue/static/src/sounds.js',
            'om_queue/static/src/display/**/*',
        ],
    },
    'application': True,
    'images': ['static/description/banner.gif'],
}
