{
    'name': 'Login as User',
    'version': '15.0.1.0.0',
    'author': 'Odoo Mates',
    'category': 'Tools',
    'description': 'Completely free. A Settings user signs in as another user in one click, works as them to '
                   'check or fix what they see, and comes back with "Back to me". Limited in time and logged. '
                   'Feedback is welcome.',
    'summary': 'Login as User, Impersonate User, Switch User, Sign in as, Act as User, Support Login, '
               'Become User, Sudo User',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'mail'],
    'data': [
        'security/om_login_as_security.xml',
        'views/res_users_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'om_login_as/static/src/**/*.js',
            'om_login_as/static/src/**/*.scss',
        ],
        'web.assets_qweb': [
            'om_login_as/static/src/**/*.xml',
        ],
    },
    'images': ['static/description/banner.png'],
    'post_init_hook': 'post_init_hook',
}
