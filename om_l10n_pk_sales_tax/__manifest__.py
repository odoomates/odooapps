{
    'name': 'Pakistan - Sales Tax Return (FBR)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Monthly sales tax return of Pakistan from the books: output tax by rate, further and extra tax, '
               'input tax with the 90% limit of section 8B, sales tax withheld, balance carried forward, due dates, '
               'checks, Excel and PDF, Eleventh Schedule withholding taxes',
    'description': 'The monthly sales tax return under the Sales Tax Act, 1990 per company: sales at the standard, '
                   'reduced, other and retail price rates, zero-rated and exempt sales, further tax and extra tax, '
                   'purchases with input tax, input tax on capital goods, the input tax above 90% of the output tax '
                   '(section 8B) kept out of the month, the sales tax withheld by buyers and by the company as '
                   'withholding agent, the balance brought forward from the previous month and carried to the next, '
                   'the tax paid by the 15th and the return filed by the 18th, each box with its journal items, '
                   'adjustments and figures changed by hand kept on recompute, checks before filing, Excel and PDF '
                   'working papers, and the filing with the IRIS reference and the CPR followed by the Tax Closing. '
                   'The taxes of the Pakistani localization have no tax grids: an editable mapping sets the box of '
                   'each tax. Adds the sales tax withholding taxes of the Eleventh Schedule (1/5, 1/10, 5% of the '
                   'gross value, whole tax), withheld when the bill is paid. Built on the shared Tax Returns module. '
                   'The Annex-A and Annex-C files come later, once the FBR publishes the templates of SRO '
                   '2271(I)/2026.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['pk'],
    'depends': ['l10n_pk', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'data/sales_tax_report.xml',
        'views/sales_tax_return_views.xml',
        'views/account_tax_views.xml',
        'views/res_config_settings_views.xml',
        'report/sales_tax_return_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
