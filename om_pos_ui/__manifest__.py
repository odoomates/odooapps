{
    'name': 'Point of Sale Themes - POS Themes',
    'version': '15.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': '8 point of sale themes and layouts for Odoo POS: Touch & Scan, Retail Dashboard, Restaurant, '
               'Big Touch, Dark Elegant, Clean Retail, Modern and Odoo standard. Custom colours per POS, dark mode, '
               'large touch buttons, barcode scan feedback, category icons. Free, Community and Enterprise.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'post_init_hook': '_om_keep_existing_look',
    'depends': ['point_of_sale'],
    'data': [
        'views/pos_category_views.xml',
        'views/pos_config_views.xml',
    ],
    'assets': {
        'point_of_sale.assets': [
            'om_pos_ui/static/src/js/**/*.js',
            'om_pos_ui/static/src/scss/utilities.scss',
            'om_pos_ui/static/src/scss/screens.scss',
            'om_pos_ui/static/src/scss/pos_ui.scss',
            'om_pos_ui/static/src/scss/pos_ui_dark.scss',
            'om_pos_ui/static/src/scss/touch.scss',
            'om_pos_ui/static/src/scss/touch_styles.scss',
            'om_pos_ui/static/src/scss/layout.scss',
            'om_pos_ui/static/src/scss/screens_after.scss',
        ],
        'web.assets_qweb': [
            'om_pos_ui/static/src/xml/**/*.xml',
        ],
        'web.assets_backend': [
            'om_pos_ui/static/src/backend/**/*',
        ],
    },
}
