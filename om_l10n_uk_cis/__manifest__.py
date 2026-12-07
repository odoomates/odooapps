{
    'name': 'United Kingdom - Construction Industry Scheme (CIS)',
    'version': '20.0.1.0.1',
    'category': 'Accounting/Localizations',
    'summary': 'UK Construction Industry Scheme for contractors: subcontractor status and verification, CIS '
               'deductions on labour taken at payment, monthly CIS300 figures with CSV and PDF, statements by email',
    'description': """
The Construction Industry Scheme (CIS) of HMRC on top of the UK localization of Odoo Community: subcontractors with
their UTR, verification number and status (gross, net 20%, unmatched 30%), labour products told apart from materials
on vendor bills, the CIS deduction added to the labour of net and unmatched subcontractors and taken when the bill
is paid (withholding taxes of Odoo Community), the monthly return per tax month (6th to 5th) with the CIS300 figures
as a list, CSV and PDF, checks before filing, nil returns, payment and deduction statements by email. The CIS taxes
for sales record the deductions your own contractors take.

The return is filed by hand on the HMRC online service: this module prepares and records it.
    """,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['gb'],
    'depends': ['l10n_uk', 'l10n_account_withholding_tax', 'om_l10n_uk_reports'],
    'data': [
        'security/ir.access.csv',
        'report/cis_reports.xml',
        'data/mail_template.xml',
        'views/res_partner_views.xml',
        'views/product_views.xml',
        'views/cis_return_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
