{
    'name': 'France - DAS2 Declaration (Fees, Commissions, Royalties)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French DAS2: the fees, commissions, brokerage and royalties paid to third parties, collected from '
               'the expense accounts, checked and exported in the file format of the DGFiP',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': ['l10n_fr_account'],
    'data': [
        'security/ir.access.csv',
        'views/res_partner_views.xml',
        'views/das2_views.xml',
        'report/report_style.xml',
        'report/das2_report.xml',
    ],
}
