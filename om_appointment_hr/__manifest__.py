{
    'name': 'Appointments - Employees',
    'version': '20.0.1.0.0',
    'category': 'Human Resources/Employees',
    'summary': 'Appointments follow the working schedule and the time off of the employees, with their job position '
    'on the booking page',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.png'],
    'depends': ['om_appointment', 'hr'],
    'data': [
        'views/hr_employee_views.xml',
        'views/om_appointment_type_views.xml',
    ],
    'auto_install': True,
}
