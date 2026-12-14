{
    'name': 'POS Receipt Designer - Custom Receipt Templates for Point of Sale',
    'version': '15.0.1.0.0',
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
        'security/ir.model.access.csv',
        'security/om_pos_receipt_security.xml',
        'views/om_pos_receipt_layout_views.xml',
        'views/pos_config_views.xml',
        'data/om_pos_receipt_layout_data.xml',
    ],
    'assets': {
        # receipt values: used by the point of sale (which loads the backend assets) and by the designer
        'web.assets_backend': [
            'om_pos_receipt_designer/static/src/receipt/**/*.js',
            'om_pos_receipt_designer/static/src/backend/**/*.js',
            'om_pos_receipt_designer/static/src/backend/*.scss',
        ],
        'point_of_sale.assets': [
            'web/static/lib/zxing-library/zxing-library.js',
            'om_pos_receipt_designer/static/src/receipt/receipt.scss',
            'om_pos_receipt_designer/static/src/pos/**/*',
        ],
        # receipt templates: the receipt templates of the point of sale are loaded in the backend too
        'web.assets_qweb': [
            'om_pos_receipt_designer/static/src/receipt/**/*.xml',
            'om_pos_receipt_designer/static/src/backend/**/*.xml',
        ],
        # styles of the receipt in the preview frames: the ones of the point of sale
        'om_pos_receipt_designer.receipt_style': [
            ('include', 'web._assets_helpers'),
            'web/static/lib/bootstrap/scss/_variables.scss',
            'web/static/lib/fontawesome/css/font-awesome.css',
            'web/static/fonts/fonts.scss',
            'point_of_sale/static/src/css/pos_receipts.css',
            'om_pos_receipt_designer/static/src/receipt/receipt.scss',
            'om_pos_receipt_designer/static/src/backend/renderer/receipt_frame.scss',
        ],
    },
}
