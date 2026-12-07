==========================================
Indonesia - PPh Withholding and e-Bupot
==========================================

The income tax (PPh) a company withholds from its payments, on top of the
Indonesian localization of Odoo Community (``l10n_id``,
``l10n_id_efaktur_coretax``) and its withholding taxes
(``l10n_account_withholding_tax``), on Odoo 20 Community Edition. The monthly
return is built on the shared Tax Returns module (``om_account_tax_return``).

Features
========

* **Tax object codes (KOP)** as data: more than 200 codes of the Coretax
  reference list with their article (PPh 4(2), 15, 22, 23, 26) and rate.
* **PPh taxes** added to the companies on the chart ``id``: PPh 23 (2 %
  services and rent of assets, 15 % royalties, interest and dividends), PPh
  4(2) (10 % land and building rent, construction and construction
  consultancy rates), PPh 22 (1.5 %), PPh 26 (20 %), on the payable accounts of
  the chart, withheld when the vendor bill is paid. PPh 23 and PPh 22 withheld
  by customers go to the prepaid tax accounts.
* **Facilities** of the income recipient with their validity: SKB exemption,
  tax borne by the government (DTP), the final rate of PP 23 / PP 55 for small
  businesses, the treaty rate of a certificate of domicile (SKD), applied on
  the payment date.
* **Bukti potong register**: one slip per payment and tax object code (BPPU
  for residents, BPNR for non-residents), with the recipient NPWP / NIK and ID
  TKU, the document, base, rate and tax, numbered by the slip sequence.
* **Coretax XML** of the slips of the month: BPPU and BPNR bulk files.
* **SPT Masa PPh Unifikasi** per month: the tax per article, payment by the
  15th and filing by the 20th of the next month, checks of the slips, Excel and
  PDF, billing code / NTPN.
* **Slips from customers**: the PPh withheld by customers, with the number and
  date of the slip received.

PPh 21 on employees belongs to payroll and is not part of this module.

Where
=====

Accounting > PPh; Accounting > Configuration > Tax Object Codes (KOP); the
partner form (PPh facilities).

Not confirmed
=============

From secondary sources, to check with a local accountant: the due dates
(payment by the 15th, filing by the 20th), the PPh 15 and PPh 22 rates, and
the codes where the Coretax reference list and PER-24/PJ/2021 differ (the
Coretax list is used).

Sources
=======

* SPT Masa PPh (Unifikasi) in Coretax, pajak.go.id.
* Coretax BPPU and BPNR templates and reference lists, pajak.go.id.
* PER-24/PJ/2021 (tax object codes), pajak.go.id.

Credits
=======

Odoo Mates, odoomates@gmail.com
