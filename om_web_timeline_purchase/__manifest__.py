{
    'name': 'Timeline View - Purchase',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Purchase',
    'summary': 'Requests for quotation and purchase orders in the history of the vendors',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_timeline', 'purchase'],
    'data': [
        'data/om_timeline_source_data.xml',
    ],
    'auto_install': True,
}
