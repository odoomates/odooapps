{
    'name': 'India - CTS-2010 Cheque Printing',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'CTS-2010 cheque layouts for Indian banks, amount in words in lakh and crore, A/c Payee crossing, '
               'cheque register and Positive Pay file',
    'description': 'Ready CTS-2010 cheque layouts (generic and per bank: SBI, HDFC, ICICI, Axis, Kotak, Federal, '
                   'Canara, Bank of Baroda, PNB, Union Bank) on the configurable cheque formats: the date in eight '
                   'boxes, the amount in words in the Indian system (lakh, crore, paise), the amount in figures '
                   'with Indian grouping, A/c Payee / Not Negotiable crossing and "or bearer" per payment, the '
                   'MICR band kept blank, the 3-month validity on the stub, a cheque register and the Positive Pay '
                   'System file for the bank.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['in'],
    'images': ['static/description/banner.gif'],
    'depends': ['om_account_check_printing', 'l10n_in'],
    'data': [
        'security/ir.access.csv',
        'data/check_format_data.xml',
        'report/report_check.xml',
        'report/report_cheque_register.xml',
        'views/check_format_views.xml',
        'views/account_payment_views.xml',
        'wizard/cheque_register_views.xml',
        'wizard/positive_pay_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
}
