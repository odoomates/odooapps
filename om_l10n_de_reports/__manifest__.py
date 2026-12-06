{
    'name': 'Germany - HGB Financial Statements (Bilanz, GuV)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'German balance sheet (§ 266 HGB) and income statement (§ 275 HGB) from the HGB tags of the SKR03 '
               'and SKR04 charts, by size of company, nature of expense or cost of sales method, with drill-down '
               'and PDF',
    'description': 'The German financial statements of the Handelsgesetzbuch: the Bilanz of § 266 HGB and the '
                   'Gewinn- und Verlustrechnung of § 275 HGB, for the year and the year before, every account '
                   'placed by the HGB tag of the German localization, presented as the size of the company asks '
                   '(§§ 267, 267a, 276 HGB), by the nature of expense method or by the cost of sales method.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['de'],
    'depends': ['l10n_de', 'om_dynamic_reports'],
    'data': [
        'security/ir.access.csv',
        'views/menu.xml',
        'views/cost_function_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
