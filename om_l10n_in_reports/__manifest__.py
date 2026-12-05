{
    'name': 'India - Schedule III Financial Statements',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Balance Sheet, Statement of Profit and Loss and Cash Flow Statement in the form of Schedule III '
               'of the Companies Act 2013 (Division I and II), trade receivables and payables ageing, in rupees, '
               'lakhs or crores, with drill-down, PDF and Excel',
    'description': 'Schedule III of the Companies Act 2013 for Indian companies: Balance Sheet and Statement of '
                   'Profit and Loss in Division I (Accounting Standards) or Division II (Ind AS) with note numbers '
                   'and the previous year, the indirect Cash Flow Statement (AS 3 / Ind AS 7), the ageing schedules '
                   'of trade receivables and trade payables (MSME, disputed), the mapping of the accounts of the '
                   'Indian charts of accounts with an editable mapping per company and a check of the unmapped '
                   'accounts.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': ['l10n_in', 'om_dynamic_reports', 'om_account_followup'],
    'data': [
        'security/ir.access.csv',
        'views/account_map_views.xml',
        'views/res_config_settings_views.xml',
        'views/account_move_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
