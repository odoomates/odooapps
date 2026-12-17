{
    'name': 'Appointments - CRM',
    'version': '20.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'An opportunity for each booking: the person booked is the salesperson, the meeting and the answers '
    'of the customer are on the opportunity',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_appointment', 'crm'],
    'data': [
        'views/crm_lead_views.xml',
        'views/om_appointment_booking_views.xml',
        'views/om_appointment_type_views.xml',
    ],
    'auto_install': True,
}
