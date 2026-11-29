{
    'name': 'Odoo Mates Theme Pro',
    'version': '20.0.1.0.0',
    'category': 'Themes/Backend',
    'summary': 'Backend theme for Odoo 20 Community: left sidebar with apps and menus, clean light design, '
               'home page with every app',
    'description': """
A new look for the Odoo 20 Community backend. The apps run down a slim rail on the left and the menus
of the open app sit beside them, so every screen is one click away and the top bar keeps only the
breadcrumbs and the systray. Light neutral surfaces, generous spacing, rounded cards and one brand
colour for the actions give a calm, modern workspace. The home page greets the user and lists the
apps.
""",
    'sequence': 10,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'depends': ['web', 'mail', 'om_chatter_position'],
    'data': [
        'data/ir_actions_client.xml',
        'views/res_users_views.xml',
    ],
    'assets': {
        # prepended: every Odoo variable is !default, and the colours derived from them are computed
        # further down the same bundle, so they must be set before Odoo's own values
        'web._assets_primary_variables': [
            ('prepend', 'om_theme_pro/static/src/scss/primary_variables.scss'),
        ],
        'web.assets_backend': [
            'om_theme_pro/static/src/scss/tokens.scss',
            'om_theme_pro/static/src/scss/components.scss',
            'om_theme_pro/static/src/shell/**/*',
            'om_theme_pro/static/src/topbar/**/*',
            'om_theme_pro/static/src/sidebar/**/*',
            'om_theme_pro/static/src/home/**/*',
            'om_theme_pro/static/src/scheme/**/*',
        ],
        # the dark palette goes before everything, light palette included, so its values win
        'web.assets_web_dark': [
            ('prepend', 'om_theme_pro/static/src/scss/dark_variables.scss'),
            'om_theme_pro/static/src/scss/theme.dark.scss',
        ],
    },
    'images': ['static/description/icon.png'],
    'installable': True,
    'application': False,
}
