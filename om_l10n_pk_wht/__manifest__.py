{
    'name': 'Pakistan - Income Tax Withholding',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Income tax withholding of Pakistan: sections 153, 155, 156A and 233 with ATL and non-ATL rates, '
               'ATL status and import, exemption certificates, CPR register, quarterly section 165 statement, '
               'certificates of deduction',
    'description': 'The income tax a company deducts from its payments under the Income Tax Ordinance, 2001: the '
                   'sections of the FBR rate card for tax year 2027 (supplies, services and contracts of section '
                   '153, rent of section 155, petroleum commission of section 156A, brokerage and commission of '
                   'section 233) with their ATL and non-ATL rates and IRIS payment codes, a withholding tax per rate '
                   'withheld when the vendor bill is paid, the rate chosen from the ATL status of the vendor on the '
                   'payment date, the import of the Active Taxpayers List, exemption certificates of section 159 '
                   '(full or reduced rate), the register of the tax payments (PSID and CPR) against the tax withheld '
                   'in the month, the quarterly withholding statement of section 165 in the columns of IRIS (Excel) '
                   'and the certificates of deduction of section 164 for the payees.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['pk'],
    'depends': ['l10n_pk'],
    'data': [
        'security/ir.access.csv',
        'data/wht_section_data.xml',
        'views/wht_section_views.xml',
        'views/wht_statement_views.xml',
        'views/res_partner_views.xml',
        'report/wht_certificate_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
