{
    'name': 'Timeline View - Invoicing',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Invoices, bills, credit notes and payments in the history of the customers and vendors',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_timeline', 'account'],
    'data': [
        'data/om_timeline_source_data.xml',
    ],
    'auto_install': True,
}
