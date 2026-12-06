=====================================
Pakistan - Sales Tax Return (FBR)
=====================================

The monthly sales tax return of the Sales Tax Act, 1990, prepared from the
books, on top of the Pakistani localization of Odoo Community (``l10n_pk``)
and the shared Tax Returns module (``om_account_tax_return``), on Odoo 20
Community Edition.

Features
========

* **Boxes from the books**: sales at the standard, reduced, other and retail
  price rates, zero-rated and exempt sales, further tax and extra tax,
  purchases with input tax, exempt purchases, input tax on capital goods, the
  sales tax withheld by buyers and the tax withheld by the company as
  withholding agent.
* **Sales Tax Mapping**: the taxes of the Pakistani chart have no tax grids;
  each tax goes to a box chosen from its template, its rate and its further
  tax flag, and the box can be changed per tax (Configuration > Sales Tax
  Mapping).
* **Section 8B**: the input tax above 90% of the output tax is kept out of the
  month (capital goods excluded) and shown, to be adjusted or refunded later
  under section 8B(2).
* **Balance carried forward** to the next month and brought forward by its
  return, with a check when the two differ.
* **Due dates**: the tax paid by the 15th and the return filed by the 18th of
  the next month; the CPR / PSID of the payment and the IRIS reference of the
  filing.
* **Eleventh Schedule** withholding taxes of a withholding agent (1/5, 1/10,
  5% of the gross value, whole tax), withheld when the bill is paid.
* From the shared frame: each box with its journal items, adjustments, figures
  changed by hand kept on recompute, checks before filing (missing NTN or
  STRN, taxes in no box, credit notes without their invoice, documents entered
  after filing), Excel and PDF working papers, filing and the Tax Closing.

The return is filed by hand in IRIS: this module prepares and records it. The
Annex-A and Annex-C files come later, once the FBR publishes the templates of
SRO 2271(I)/2026.

Where
=====

Accounting > Sales Tax > Sales Tax Returns; Accounting > Configuration > Sales
Tax Mapping; Settings: Accounting > Tax Returns > Pakistan: Sales Tax (STRN).

Credits
=======

Odoo Mates, odoomates@gmail.com
