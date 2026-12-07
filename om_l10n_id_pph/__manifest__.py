{
    'name': 'Indonesia - PPh Withholding and e-Bupot',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'summary': 'Income tax withholding of Indonesia: PPh 4(2), 22, 23 and 26 taxes, tax object codes (KOP), '
               'SKB / DTP / PP 23 / SKD facilities, bukti potong register, Coretax BPPU and BPNR XML, monthly '
               'SPT Masa PPh Unifikasi, slips received from customers',
    'description': 'The income tax (PPh) a company withholds from its payments, on top of the withholding taxes of '
                   'Odoo: PPh 4(2), PPh 22, PPh 23 and PPh 26 taxes on the payable accounts of the Indonesian chart '
                   'of accounts, withheld when the vendor bill is paid, each with its tax object code (Kode Objek '
                   'Pajak) from the Coretax reference list of more than 200 codes; the facilities of the income '
                   'recipient with their validity (SKB exemption, tax borne by the government, the final rate of '
                   'PP 23 / PP 55 for small businesses, the tax treaty rate of a certificate of domicile) applied '
                   'on the payment date; the register of the withholding slips (bukti potong: BPPU for residents, '
                   'BPNR for non-residents) built from the payments, with the recipient NPWP / NIK and ID TKU; the '
                   'monthly SPT Masa PPh Unifikasi on the shared Tax Returns module with the tax per article, the '
                   'payment by the 15th and the filing by the 20th, checks of the slips and the BPPU and BPNR XML '
                   'files for the import in Coretax; the PPh 23 and PPh 22 withheld by customers on the prepaid tax '
                   'accounts, with the slips received.',
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'countries': ['id'],
    'depends': ['l10n_id_efaktur_coretax', 'l10n_account_withholding_tax', 'om_account_tax_return'],
    'data': [
        'security/ir.access.csv',
        'data/kop_data.xml',
        'data/spt_pph_report.xml',
        'views/kop_views.xml',
        'views/pph_facility_views.xml',
        'views/bupot_views.xml',
        'views/pph_return_views.xml',
        'views/account_tax_views.xml',
        'views/res_partner_views.xml',
        'views/withholding_line_views.xml',
        'report/pph_return_report.xml',
        'views/menu.xml',
    ],
    'installable': True,
    'application': False,
}
