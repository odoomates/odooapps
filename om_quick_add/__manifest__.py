{
    'name': 'Quick Add Products',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Add products to sales orders, purchase orders, invoices, bills and transfers in seconds: '
               'paste a list from Excel or an email, scan barcodes, re-order from the customer or vendor history, '
               'copy lines from another document',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['product', 'barcodes'],
    'data': [
        'security/ir.access.csv',
        'wizard/quick_add_paste_views.xml',
        'wizard/quick_add_history_views.xml',
        'wizard/quick_add_copy_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_quick_add/static/src/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
}
