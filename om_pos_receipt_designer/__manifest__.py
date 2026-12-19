{
    'name': 'POS Receipt Designer - Custom Receipt Templates for Point of Sale',
    'version': '20.0.1.0.4',
    'category': 'Sales/Point of Sale',
    'summary': 'POS receipt designer: 40+ point of sale receipt templates in a design gallery, live preview, '
               'logo, colours, black and white thermal, second language, country styles, tax table, QR code, '
               'barcode, thank you text, section order, 58mm and 80mm paper and A4. Same receipt on screen, '
               'print, email and reprint. Community and Enterprise.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['point_of_sale'],
    'data': [
        'security/ir.access.csv',
        'receipt/pos_order_receipt.xml',
        'views/om_pos_receipt_layout_views.xml',
        'views/res_config_settings_views.xml',
        'data/om_pos_receipt_layout_data.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'om_pos_receipt_designer/static/src/app/**/*',
        ],
        'web.assets_backend': [
            'om_pos_receipt_designer/static/src/backend/**/*',
        ],
    },
}
