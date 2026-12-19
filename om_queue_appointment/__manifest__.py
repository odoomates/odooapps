{
    'name': 'Queue for Appointments',
    'version': '20.0.1.0.0',
    'category': 'Services',
    'summary': 'Check in an appointment and the customer gets a queue token, linked to the booking',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_queue', 'om_appointment'],
    'data': [
        'views/om_appointment_type_views.xml',
        'views/om_appointment_booking_views.xml',
        'views/om_queue_token_views.xml',
    ],
    'auto_install': True,
}
