{
    'name': 'GCC - Bank Statement Import Base',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Common base of the bank statement readers of UAE, Saudi Arabia, Oman, Bahrain, Qatar and Kuwait: '
               'columns and balances in English or Arabic, Arabic digits, IBANs and currencies',
    'description': 'The base shared by the bank statement modules of the GCC countries (United Arab Emirates, Saudi '
                   'Arabia, Oman, Bahrain, Qatar, Kuwait), on the bank table reader of the Bank Statement Import: '
                   'the names of the columns and of the balance rows written in English or in Arabic, Arabic digits '
                   'and separators, the currencies written next to an amount, and the length, bank code and check '
                   'digits of the IBANs of the six countries. It reads no file by itself: the country modules add '
                   'their banks on top of it.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['ae', 'sa', 'om', 'bh', 'qa', 'kw'],
    'images': ['static/description/banner.gif'],
    'depends': ['om_account_bank_statement_import'],
    'data': [],
    'installable': True,
    'application': False,
}
