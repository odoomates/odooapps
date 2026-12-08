{
    'name': 'Readonly Users',
    'version': '15.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Tools',
    'description': 'Completely free. One checkbox on the user form makes a user read only: they open and read '
                   'everything their access rights allow, and cannot create, edit or delete anything, post '
                   'messages, plan activities, follow records or upload files. Feedback is welcome.',
    'summary': 'Readonly User, Read Only User, Read-only User, Read-only Access, View Only User, '
               'Read Only Mode, Auditor Access, No Edit, No Create, No Delete',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'mail'],
    'data': [
        'views/res_users_views.xml',
    ],
    'images': ['static/description/banner.png'],
}
