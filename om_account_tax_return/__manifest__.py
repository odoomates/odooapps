{
    'name': 'Tax Returns',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Tax returns from the tax report of your localization: periods, due dates, boxes with drill-down, '
               'adjustments kept on recompute, checks before filing, filing reference, Tax Closing, Excel and PDF',
    'description': 'A register of the tax returns of each company: monthly, quarterly or yearly tax periods with '
                   'their due date, the boxes read from the tax report of the localization (VAT, GST, sales tax) '
                   'with the journal items behind each box, adjustments with their reason and figures changed by '
                   'hand that stay when the return is computed again, the totals following them, checks of the '
                   'documents of the period (drafts, credit notes without their invoice, taxes that reach no box, '
                   'entries posted after filing), draft and filed with the reference of the tax authority, the Tax '
                   'Closing that locks the period, and an Excel and PDF working paper with the listing of the sales '
                   'and purchases of each box. Country modules add their own checks and layouts.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'depends': ['accounting_pdf_reports'],
    'data': [
        'security/ir.access.csv',
        'views/tax_return_views.xml',
        'views/res_config_settings_views.xml',
        'report/tax_return_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
