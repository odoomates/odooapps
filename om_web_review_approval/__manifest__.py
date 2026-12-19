{
    'name': 'Review View - Approvals',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Go through the requests waiting for your approval one at a time: approve or refuse with one key',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_web_review', 'om_approval'],
    'data': [
        'views/approval_request_views.xml',
    ],
    'auto_install': True,
}
