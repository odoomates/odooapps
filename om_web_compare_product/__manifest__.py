{
    'name': 'Compare View - Products',
    'version': '20.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Compare products side by side: prices, cost, attributes, category, weight and volume, '
               'sales and purchase settings, vendor prices and stock when Inventory is installed',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_compare', 'product'],
    'data': [
        'views/product_views.xml',
    ],
    'auto_install': True,
}
