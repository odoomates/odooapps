{
    'name': 'Magento 2 Connector',
    'version': '20.0.1.0.4',
    'author': 'Odoo Mates',
    'category': 'Sales',
    'summary': 'Magento 2 Connector: sync products, stock, customers, orders, refunds and shipments between Magento 2 and Odoo, Magento Integration, Adobe Commerce',
    'description': 'Connect Magento 2 stores to Odoo: websites and store views, categories, products both ways '
                   '(simple, configurable, bundle, grouped, downloadable) with prices per website and images, '
                   'customers and B2B companies, orders with automatic invoicing and payment, cancellations and '
                   'refunds both ways, stock with inventory sources, shipments with tracking numbers, field '
                   'mapping, by scheduled imports or webhooks and a queue.',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_connector_base', 'sale_management', 'stock_delivery'],
    'data': [
        'security/om_magento_groups.xml',
        'security/ir.access.csv',
        'data/product_data.xml',
        'data/order_status_data.xml',
        'views/om_magento_store_views.xml',
        'views/om_magento_product_views.xml',
        'views/sale_order_views.xml',
        'views/om_magento_setup_images.xml',
        'wizard/om_magento_wizard_views.xml',
        'views/om_magento_config_views.xml',
        'views/menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_magento/static/src/setup_wizard.scss',
            'om_magento/static/src/store_kanban.scss',
        ],
    },
    'images': ['static/description/banner.gif'],
    'application': True,
}
