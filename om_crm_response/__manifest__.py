{
    'name': 'CRM Reply Time',
    'version': '20.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Reply-time targets on leads: answer within N working hours, warning before, team leader after, '
               'reply time report by team and salesperson',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['crm'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron.xml',
        'views/om_crm_response_rule_views.xml',
        'views/om_crm_response_views.xml',
        'views/crm_lead_views.xml',
        'views/crm_team_views.xml',
        'views/menu.xml',
    ],
    'demo': [
        'demo/om_crm_response_demo.xml',
    ],
}
