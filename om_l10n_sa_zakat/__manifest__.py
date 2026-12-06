{
    'name': 'Saudi Arabia - Zakat',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Saudi zakat return working paper by the indirect method: zakat base from the IFRS statements, '
               'minimum and maximum limits, Hijri or Gregorian rate, Saudi and foreign shares, provision entry',
    'description': 'The zakat of a Saudi company per fiscal year by the indirect (sources of funds) method of the '
                   'Zakat Implementing Regulations: equity and its equivalents at the end of the year, non-current '
                   'liabilities within the deducted assets, the adjustments to the net profit, the deducted assets '
                   '(net fixed assets, intangible assets, investments, deferred tax asset), the minimum and maximum '
                   'limits of the base, the rate for a Hijri or a Gregorian year, the zakat of the Saudi and GCC '
                   'shareholders and the income tax of the foreign shareholders, a draft provision entry on the Zakat '
                   'journal, Draft and Filed with the ZATCA reference, and the working paper in Excel and PDF. The '
                   'figures come from the shared IFRS Financial Statements module, with the Saudi accounts placed by '
                   'Saudi Arabia - IFRS Financial Statements.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['sa'],
    'depends': ['om_l10n_sa_reports'],
    'data': [
        'security/ir.access.csv',
        'views/zakat_return_views.xml',
        'report/zakat_return_report.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
