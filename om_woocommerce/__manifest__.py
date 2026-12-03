{
    'name': 'WooCommerce Connector',
    'version': '1.0.1',
    'author': 'Odoo Mates',
    'category': 'Sales',
    'summary': 'WooCommerce, WooCommerce Connector, WooCommerce Integration, WooCommerce Odoo, WordPress, Webhooks',
    'description': 'Connect WooCommerce stores to Odoo: products both ways with prices and images, stock both ways, '
                   'customers, orders with automatic invoicing and payment, carriers, completion with tracking '
                   'numbers, refunds and cancellations, meta data, through webhooks and a queue.',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_connector_base', 'sale_management', 'stock_delivery'],
    'data': [
        'security/om_woocommerce_groups.xml',
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'data/product_data.xml',
        'data/order_status_data.xml',
        'views/om_woocommerce_store_views.xml',
        'views/om_woocommerce_product_views.xml',
        'views/om_woocommerce_coupon_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/digest_views.xml',
        'wizard/om_woocommerce_wizard_views.xml',
        'views/om_woocommerce_config_views.xml',
        'views/menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_woocommerce/static/src/setup_wizard.scss',
            'om_woocommerce/static/src/store_kanban.scss',
        ],
    },
    'images': ['static/description/banner.gif'],
    'application': True,
}
