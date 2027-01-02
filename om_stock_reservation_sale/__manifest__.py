{
    'name': 'Advanced Stock Reservation - Sales',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'Hold the stock of a quotation until a date: it goes to the order when the quotation is confirmed '
               'and back to the others when it is cancelled or the date is over. Sales teams and order values in '
               'the priority rules, quantities kept back for a sales team',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_stock_reservation', 'sale_stock'],
    'data': [
        'security/ir.access.csv',
        'wizard/om_stock_reservation_sale_hold_views.xml',
        'views/om_stock_reservation_views.xml',
        'views/sale_order_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'auto_install': True,
}
