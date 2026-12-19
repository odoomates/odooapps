{
    'name': 'Timeline View - Customer History',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Timeline view for any model and the full history of a customer or vendor in one feed: '
               'quotations, orders, invoices, payments, leads, tasks, emails and activities by date',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['web', 'mail', 'contacts'],
    'data': [
        'security/ir.access.csv',
        'data/om_timeline_source_data.xml',
        'views/om_timeline_source_views.xml',
        'views/res_partner_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_web_timeline/static/src/feed/**/*',
            'om_web_timeline/static/src/history/**/*',
        ],
        'web.assets_backend_lazy': [
            'om_web_timeline/static/src/view/**/*',
        ],
    },
}
