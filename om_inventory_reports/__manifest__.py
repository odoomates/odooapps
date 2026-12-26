{
    'name': 'Inventory Reports',
    'version': '19.0.1.1.1',
    'category': 'Inventory/Inventory',
    'summary': 'Inventory reports on screen with filters, export to PDF and Excel: stock on hand, stock at date, '
               'stock card, product ledger, inventory summary, negative stock, stock ageing, slow moving, '
               'dead stock, ABC analysis, stock turnover, FSN analysis, stock-out forecast, demand forecast, '
               'overstock, reorder report, warehouse stock',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['stock', 'om_report_engine'],
    'data': [
        'security/ir.model.access.csv',
        'wizard/om_inventory_forecast_rules_views.xml',
        'views/menu.xml',
    ],
}
