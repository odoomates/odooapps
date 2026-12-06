{
    'name': 'India - MSME Payments and Section 43B(h)',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'Indian MSME suppliers: Udyam data, 45-day payment limit, overdue warnings, section 43B(h) '
               'disallowance, interest on late payment and MSME Form 1',
    'description': 'Udyam registration of micro, small and medium suppliers on the PAN entity (number check, '
                   'type, activity, dates, certificate), payment limit of section 15 of the MSMED Act on each vendor '
                   'bill (agreed days up to 45, otherwise 15 days from acceptance), MSME dues list and warnings on '
                   'bills and payments, section 43B(h) disallowance per financial year, interest of section 16 '
                   '(three times the RBI bank rate, monthly rests) with an optional journal entry, MSME Form 1 '
                   'half-yearly data in Excel and the figures of the dues to micro and small enterprises for the '
                   'notes to the accounts.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['in'],
    'depends': ['account', 'l10n_in', 'om_l10n_in_reports'],
    'data': [
        'security/ir.access.csv',
        'data/msme_bank_rate_data.xml',
        'views/res_partner_views.xml',
        'views/account_move_views.xml',
        'views/account_payment_register_views.xml',
        'views/msme_bank_rate_views.xml',
        'views/res_config_settings_views.xml',
        'views/msme_disallowance_views.xml',
        'views/msme_form1_views.xml',
        'views/msme_interest_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
