===================================================
United Kingdom - Construction Industry Scheme (CIS)
===================================================

The Construction Industry Scheme of HMRC for contractors, on top of the UK
localization and the withholding taxes of Odoo Community
(``l10n_account_withholding_tax``), on Odoo 20 Community Edition.

Features
========

* **Subcontractors**: CIS status (gross 0 %, net 20 %, unmatched 30 %),
  verification number and date per company, with the UTR, company number and
  National Insurance number of the partner identifiers.
* **Labour and materials**: products marked as CIS labour; on the vendor bills
  of a net or unmatched subcontractor, the CIS deduction of its rate is added
  to the labour, and taken when the bill is paid (a withholding tax of Odoo
  Community, posted to CIS Deductions Payable).
* **Monthly return** per tax month (6th to 5th, due the 19th): per
  subcontractor the total payments without VAT, the cost of materials and the
  amount deducted, read from the payments of the month and the bills they
  paid; nil returns.
* **Checks before filing**: employer reference, UTR, verification numbers,
  deductions that are not the rate of the status, payments not matched with a
  bill, previous month not filed; the employment status and verification
  declarations.
* **CIS300 figures** as CSV and PDF (payments and materials in whole pounds),
  Mark as Filed with the HMRC submission reference.
* **Payment and deduction statements** per subcontractor, in PDF and by email.
* **CIS taxes for sales**: the deductions your own contractors take from your
  invoices go to CIS Deductions Suffered.

The return is filed by hand on the HMRC online service (CIS online): this
module prepares and records it. Online verification of subcontractors and the
electronic filing need credentials of HMRC and are not part of it.

Where
=====

Accounting > Reporting > United Kingdom > CIS Returns; Accounting > Vendors >
CIS Subcontractors; Settings: Accounting > Vendor Bills > Construction
Industry Scheme.

Credits
=======

Odoo Mates, odoomates@gmail.com
