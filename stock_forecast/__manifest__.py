# -*- coding: utf-8 -*-

{
    'name': 'Inventory Forecast',
    'version': '12.0.1.0.1',
    'summary': 'Inventory Forecast Analysis',
    'author': 'Odoo Mates, Odoo SA',
    'company': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'category': 'Inventory',
    'license': 'LGPL-3',
    'depends': ['stock'],
    'data': [
          'views/stock_forecast.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'auto_install': False,
    'application': False,
}

