{
    'name': 'Map View - Contacts',
    'version': '20.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Contacts on a map: pins of customers and vendors, colour by group, locate missing addresses',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_map', 'contacts'],
    'data': [
        'views/res_partner_views.xml',
    ],
    'auto_install': True,
}
