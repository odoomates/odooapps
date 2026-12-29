{
    'name': 'Website Helpdesk',
    'version': '18.0.1.0.0',
    'category': 'Website/Website',
    'summary': 'Helpdesk ticket form on your website: a Help page with the teams, a ticket form per team '
               'with attachments, the ticket number on the confirmation page and a link to the portal',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['om_helpdesk', 'website'],
    'data': [
        'security/ir.model.access.csv',
        'security/website_helpdesk_rules.xml',
        'data/website_helpdesk_data.xml',
        'views/helpdesk_team_views.xml',
        'views/website_helpdesk_templates.xml',
    ],
    'demo': ['data/website_helpdesk_demo.xml'],
    'images': ['static/description/banner.png'],
}
