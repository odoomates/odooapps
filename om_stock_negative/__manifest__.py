{
    'name': 'Negative Stock Control',
    'version': '19.0.1.0.0',
    'category': 'Supply Chain/Inventory',
    'summary': 'Allow, warn or block negative stock per product, category, location, warehouse or company: '
               'one check of the whole transfer before validation, backorder for what is missing, other '
               'locations, override with a reason, exceptions until a date and a log',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['stock'],
    'data': [
        'security/om_stock_negative_security.xml',
        'security/ir.model.access.csv',
        'security/om_stock_negative_rules.xml',
        'data/ir_actions_server_data.xml',
        'wizard/om_stock_negative_check_views.xml',
        'views/om_stock_negative_log_views.xml',
        'views/om_stock_negative_exception_views.xml',
        'views/product_views.xml',
        'views/stock_location_views.xml',
        'views/stock_warehouse_views.xml',
        'views/stock_picking_views.xml',
        'views/res_config_settings_views.xml',
        'views/om_stock_negative_menus.xml',
    ],
    'images': ['static/description/banner.png'],
}
