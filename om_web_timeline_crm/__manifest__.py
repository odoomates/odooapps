{
    'name': 'Timeline View - CRM',
    'version': '20.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Leads and opportunities in the history of the customers',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_web_timeline', 'crm'],
    'data': [
        'data/om_timeline_source_data.xml',
    ],
    'auto_install': True,
}
