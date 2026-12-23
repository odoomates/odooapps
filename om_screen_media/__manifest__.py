{
    'name': 'Screen Media Player',
    'version': '20.0.1.0.0',
    'category': 'Services',
    'summary': 'Images, videos and YouTube on the public screens of Odoo Mates: the queue display and the order board',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['web'],
    'assets': {
        'web.assets_backend': [
            'om_screen_media/static/src/sounds.js',
        ],
        'web.assets_frontend': [
            'om_screen_media/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.gif'],
}
