{
    'name': 'Appointments',
    'version': '20.0.1.0.0',
    'category': 'Productivity/Calendar',
    'summary': 'Online booking page for people and rooms: customers choose a free time in their own time zone, '
    'the meeting goes to the calendar with a video link, reminders, and a link to move or cancel',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['calendar', 'portal', 'resource', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        'data/mail_template_data.xml',
        'data/calendar_alarm_data.xml',
        'data/portal_entry_data.xml',
        'views/om_appointment_booking_views.xml',
        'views/om_appointment_resource_views.xml',
        'views/om_appointment_type_views.xml',
        'views/calendar_event_views.xml',
        'views/res_config_settings_views.xml',
        'views/om_appointment_menus.xml',
        'views/om_appointment_templates.xml',
        'views/portal_templates.xml',
    ],
    'demo': [
        'demo/om_appointment_demo.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'om_appointment/static/src/interactions/**/*',
            'om_appointment/static/src/scss/**/*',
        ],
    },
    'application': True,
}
