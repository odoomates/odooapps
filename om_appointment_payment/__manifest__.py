{
    'name': 'Appointments - Online Payment',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Payment',
    'summary': 'Customers pay when they book an appointment: the time is held for some minutes, and free again '
    'when the payment does not come',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_appointment', 'payment'],
    'data': [
        'data/ir_cron_data.xml',
        'views/om_appointment_booking_views.xml',
        'views/om_appointment_type_views.xml',
        'views/om_appointment_templates.xml',
    ],
    'auto_install': True,
}
