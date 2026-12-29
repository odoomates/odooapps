{
    'name': 'Website Subscriptions',
    'version': '18.0.1.0.1',
    'category': 'Website/Website',
    'summary': 'Sell subscriptions on your online shop: recurring plans on the product page, recurring '
               'prices in the shop and the cart, saved payment methods at checkout',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['website_sale', 'om_sale_subscription'],
    'data': [
        'views/subscription_plan_views.xml',
        'views/product_template_views.xml',
        'views/res_config_settings_views.xml',
        'views/website_sale_templates.xml',
    ],
    'demo': ['data/website_subscription_demo.xml'],
    'assets': {
        'web.assets_frontend': [
            'om_website_sale_subscription/static/src/js/*.js',
            'om_website_sale_subscription/static/src/scss/*.scss',
        ],
    },
    'images': ['static/description/banner.png'],
}
