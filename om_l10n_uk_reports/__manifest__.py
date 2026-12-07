{
    'name': 'United Kingdom - Financial Statements (Companies Act formats)',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'UK balance sheet and profit and loss account in the formats of the Small Companies Regulations '
               '(SI 2008/409): Balance Sheet Format 1, Profit and Loss Formats 1 and 2, micro-entity formats, '
               'with drill-down, PDF and Excel',
    'description': 'The statutory formats of Schedule 1 to the Small Companies and Groups (Accounts and Directors\' '
                   'Report) Regulations 2008 (SI 2008/409) for UK companies: the Balance Sheet in Format 1 (items '
                   'A to K), the Profit and Loss Account by function (Format 1) and by nature (Format 2), the '
                   'micro-entity balance sheet and profit and loss account, each with the previous year; the '
                   'accounts of the UK chart placed by their code, an editable mapping per company for the others, '
                   'and the Companies House number, UTR and National Insurance number as partner identifiers.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['gb'],
    'depends': ['l10n_uk', 'om_dynamic_reports'],
    'data': [
        'security/ir.access.csv',
        'views/account_map_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
