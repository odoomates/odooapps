{
    'name': 'Warehouse Operations Dashboard',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'The work of the warehouse in the Dashboards app: to receive, pick and ship today, late transfers, '
               'waiting for stock, backorders, throughput by day and user, on time rate, count accuracy, negative '
               'stock and expiring lots',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['spreadsheet_dashboard', 'stock'],
    'data': [
        'data/dashboards.xml',
    ],
    'images': ['static/description/banner.png'],
}
