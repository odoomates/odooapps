{
    'name': 'Indonesia - SPT Masa PPN and Input VAT',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Monthly VAT return of Indonesia (SPT Masa PPN) from the books: exports, domestic deliveries, '
               'deliveries to VAT collectors, VAT not collected or exempt, PPnBM, input VAT on imports and '
               'domestic purchases, overpayment carried forward, supplier e-Faktur numbers, Coretax checks, '
               'Retur Faktur Masukan XML, Excel and PDF',
    'description': 'The SPT Masa PPN per company and month, on the shared Tax Returns module: the deliveries '
                   '(exports, domestic deliveries with the VAT collected by the company, deliveries to VAT '
                   'collectors with codes 02 and 03, VAT not collected with code 07, VAT exempt with code 08, '
                   'luxury goods sales tax), the input VAT (imports and foreign services, creditable domestic '
                   'purchases, input VAT not credited), the overpayment brought forward from the previous month '
                   'and carried to the next, the VAT to pay by the end of the next month, each box with its '
                   'journal items, adjustments and figures changed by hand kept on recompute, amounts in whole '
                   'rupiah. Vendor bills get the number and date of the supplier e-Faktur (17 digits, checked), '
                   'the import document (PIB) and whether the input VAT is credited. Checks before the Coretax '
                   'filing: sales without an e-Faktur, bills without a tax invoice number, duplicate numbers, '
                   'collector taxes without code 02 or 03. The Retur Faktur Masukan XML for the vendor refunds of '
                   'the month in the Coretax template. The taxes of the Indonesian localization have no tax grids: '
                   'an editable mapping sets the box of each tax. Built on top of the e-Faktur output of Odoo '
                   '(Coretax), which it does not change.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['id'],
    'depends': ['l10n_id_efaktur_coretax', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'data/spt_ppn_report.xml',
        'views/ppn_return_views.xml',
        'views/account_tax_views.xml',
        'views/account_move_views.xml',
        'report/ppn_return_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
