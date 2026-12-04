{
    'name': 'France - Intrastat (DEB, EMEBI and VAT Summary Statement)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'French DEB on DEBWEB2: statistical survey (EMEBI) and VAT summary statement (état récapitulatif), '
               'régime codes, department, DTI+ XML file, survey years and checks',
    'description': 'The French layer of the Intrastat Reports module: régime codes 11, 19, 21, 25, 26, 29 and 31 '
                   'from the flow, the nature of transaction and the credit notes, the department of the goods, '
                   'the declarant and the customs approval number, the yearly survey obligation with its threshold, '
                   'the checks of the customs and the DTI+ XML files of DEBWEB2 for the statistical survey and the '
                   'VAT summary statement of intra-EU supplies.',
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
    'installable': True,
    'application': False,
}
