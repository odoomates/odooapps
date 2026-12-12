{
    'name': 'France - Intrastat (EMEBI and VAT Summary Statement)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French statistical survey (EMEBI) and VAT summary statement (état récapitulatif), which replaced the '
               'DEB in 2022, on DEBWEB2: régime codes, department, DTI+ XML file, survey years and checks',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['fr'],
    'depends': ['om_account_intrastat', 'l10n_fr_account'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/om_l10n_fr_intrastat_year_views.xml',
        'views/om_intrastat_declaration_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
}
