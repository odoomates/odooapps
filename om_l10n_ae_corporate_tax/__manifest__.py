{
    'name': 'UAE - Corporate Tax Return',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'UAE corporate tax return working paper: accounting income from the IFRS statements, '
               'non-deductible expenses and exempt income from tagged accounts, Small Business Relief, free zone, '
               'interest limitation, tax losses, 0 % band and 9 %, related parties, provision entry, Excel and PDF',
    'description': 'Prepares the UAE corporate tax return (Federal Decree-Law No. 47 of 2022) of a tax period from '
                   'the books: the accounting schedule and the accounting income from the IFRS statements, the '
                   'adjustments from the accounts carrying the tags of the corporate tax categories (client '
                   'entertainment, fines, donations, exempt dividends, participation exemption...), manual '
                   'adjustments kept when it is computed again, the elections (Small Business Relief, Qualifying '
                   'Free Zone Person, realisation basis, foreign permanent establishment), the general interest '
                   'deduction limitation, the tax losses, the tax and the foreign tax credit, the related parties '
                   'and connected persons schedule with the disclosure thresholds, the provision entry and the '
                   'working paper in Excel and PDF. Every legal amount and limit is a setting.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['ae'],
    'depends': ['om_l10n_ae_reports'],
    'data': [
        'security/ir.access.csv',
        'data/ct_category_data.xml',
        'views/ct_return_views.xml',
        'views/res_config_settings_views.xml',
        'report/ct_return_report.xml',
    ],
    'installable': True,
    'application': False,
}
