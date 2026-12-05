{
    'name': 'India - TDS and TCS Compliance',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'TDS / TCS thresholds, lower deduction certificates, higher rate without PAN, challans, '
               'quarterly statements 26Q / 27Q / 27EQ and 140 / 144 / 143, Form 16A / 27D, 26AS reconciliation',
    'description': 'Indian TDS and TCS on top of the withholding taxes of the Indian localization: thresholds per '
                   'section and financial year with the running total per PAN, lower and nil deduction '
                   'certificates with their amount limit, the higher rate when the PAN is missing or inoperative, '
                   'a challan register, the quarterly statements with the file for the File Validation Utility '
                   'and Excel, Form 16A / 27D tracking and the TDS receivable reconciliation with 26AS / AIS. '
                   'Income-tax Act 1961 and Income-tax Act 2025 sections, chosen by date.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'countries': ['in'],
    'images': ['static/description/banner.gif'],
    'depends': ['l10n_in'],
    'data': [
        'security/ir.access.csv',
        'data/om_tds_section_data.xml',
        'views/om_tds_section_views.xml',
        'views/om_tds_certificate_views.xml',
        'views/om_tds_challan_views.xml',
        'views/om_tds_return_views.xml',
        'views/om_tds_form16_views.xml',
        'views/om_tds_26as_views.xml',
        'views/account_move_views.xml',
        'views/l10n_in_pan_entity_views.xml',
        'views/account_tax_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'post_init_hook': '_post_init_hook',
    'installable': True,
}
