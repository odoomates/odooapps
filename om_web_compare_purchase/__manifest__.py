{
    'name': 'Compare View - Purchase',
    'version': '20.0.1.0.0',
    'category': 'Inventory/Purchase',
    'summary': 'Compare RFQs and purchase orders side by side: vendor, dates, lead time, payment terms, '
               'totals and unit price per product, cheapest offer highlighted',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_compare', 'purchase'],
    'data': [
        'views/purchase_order_views.xml',
    ],
    'auto_install': True,
}
