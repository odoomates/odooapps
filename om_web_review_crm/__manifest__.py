{
    'name': 'Review View - Leads',
    'version': '20.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Triage leads one at a time: assign to me, convert to opportunity or mark lost with one key',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['om_web_review', 'crm'],
    'data': [
        'views/crm_lead_views.xml',
    ],
    'auto_install': True,
}
