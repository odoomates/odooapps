===================================
Pakistan - Income Tax Withholding
===================================

The income tax a company deducts from its payments under the Income Tax
Ordinance, 2001, on top of the Pakistani localization and the withholding
taxes of Odoo Community (``l10n_account_withholding_tax``), on Odoo 20
Community Edition.

Features
========

* **Sections as data**: the sections of the FBR Withholding Income Tax Rate
  Card for tax year 2027 (supplies, services and contracts of section 153,
  rent of companies under section 155, petroleum commission of section 156A,
  brokerage and commission of section 233) with their ATL and non-ATL rates,
  their legal reference and their IRIS payment code.
* **Taxes**: a withholding tax at the ATL rate per section, and one at the
  non-ATL rate (archived), credited to Income tax Withholding Payable and
  withheld when the bill is paid.
* **ATL status**: on the vendor, with the date checked; the payment withholds
  at the non-ATL rate from a vendor not on the Active Taxpayers List. Import
  of the ATL file (CSV or Excel) matched on the NTN and the CNIC.
* **Exemption certificates** (section 159): full exemption or reduced rate,
  per section, with validity dates and exemption code, applied on the payment
  date.
* **Tax payments (CPR)**: the PSID and the CPR per month and payment code,
  against the tax withheld in the books.
* **Withholding statement** (section 165), quarterly, due the 20th of the
  month after the quarter: the payments with the NTN or CNIC, payment code,
  amount and tax, exported in the columns of the IRIS statement (Excel);
  lines added by hand for exempt payments; nil statements; revised
  statements.
* **Certificates of deduction** (section 164) per payee, in PDF.

The statement is filed by hand in IRIS. The rent of individuals and AOPs
(slab rates), the payroll (section 149) and the collection sections are not
part of this module.

Where
=====

Accounting > Withholding Tax; Accounting > Configuration > Withholding
Sections; the vendor form, tab Invoicing.

Credits
=======

Odoo Mates, odoomates@gmail.com
