{
    'name': 'POS UI - Touch & Scan Point of Sale Theme, Dark Mode & Modern Retail Screens',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Touch and barcode scanner point of sale UI and modern POS theme for retail: scan-ready bar with '
               'scan feedback, large touch targets, retail dashboard, clean retail, dark elegant, big touch '
               'and restaurant looks with category icons, welcome banner and status bar, product cards with prices, '
               'category sidebar, '
               'favourites and recent products, cart with plus/minus buttons, payment screen with quick cash notes '
               'and order summary, dark mode, compact density and touch-friendly layout for desktop, tablet and '
               'phone. Settings per POS. Community and Enterprise.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'post_init_hook': '_om_keep_existing_look',
    'depends': ['point_of_sale'],
    'data': [
        'views/pos_category_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'om_pos_ui/static/src/app/**/*',
            'om_pos_ui/static/src/scss/**/*',
        ],
        'web.assets_backend': [
            'om_pos_ui/static/src/backend/**/*',
        ],
    },
}
