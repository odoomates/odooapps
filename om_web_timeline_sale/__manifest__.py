{
    'name': 'Timeline View - Sales',
    'version': '20.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Quotations and sales orders in the history of the customers, timeline view of sales orders',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_timeline', 'sale'],
    'data': [
        'data/om_timeline_source_data.xml',
        'views/sale_order_views.xml',
    ],
    'auto_install': True,
}
