===========================
United Kingdom - VAT Return
===========================

The UK VAT return (VAT100) on top of the UK localization of Odoo Community
(``l10n_uk``), built on the shared **Tax Returns** module
(``om_account_tax_return``): this module holds the UK part only (the boxes,
the rounding, the schemes, the checks and the file).

Features
========

* **Returns per company and VAT period**: monthly, quarterly (any stagger) or
  yearly; the due date is one month and seven days after the end of the period
  (two months for annual accounting). The period key of the HMRC obligation is
  kept on the return.
* **The 9 boxes** from the tax grids of the UK tax report of the localization,
  with the journal items behind each box, adjustments and figures changed by
  hand kept when computed again.
* **Rounding as HMRC takes the figures**: boxes 1 to 5 in pounds and pence,
  box 5 shown positive with "payment" or "repayment", boxes 6 to 9 in whole
  pounds.
* **Flat Rate Scheme** (VAT Notice 733, company option): box 1 is the flat rate
  of the VAT-inclusive turnover, box 6 that turnover, box 4 only the VAT on
  capital goods of 2,000 GBP or more.
* **Cash accounting**: the cash basis taxes of Odoo (Taxes based on payment)
  are reused; the checks list the domestic taxes still due on the invoice
  date.
* **Checks before filing**: VAT registration number, period key, flat rate,
  whole pounds, Northern Ireland boxes 2 and 8 outside the Northern Ireland
  chart, cash accounting taxes, corrections of earlier returns above the VAT652
  limit, plus the checks of the Tax Returns module (drafts, lock date, books
  changed since the computation).
* **Bridging file** (CSV) with the VRN, the period and the 9 boxes, for the
  MTD bridging software of your choice; Excel and PDF working papers.
* **Filing**: Mark as Filed keeps the boxes and the HMRC receipt; Close Taxes
  posts the tax closing entry and locks the period.

Direct submission to HMRC is in the separate module **United Kingdom - MTD
VAT Submission** (``om_l10n_uk_mtd``), with your own HMRC application.

Where
=====

Accounting > Reporting > United Kingdom: VAT Returns, VAT Checks. Settings:
Accounting > Tax Returns (period) and Flat Rate Scheme.

Not confirmed yet
=================

* Boxes 6 to 9: the pence are dropped, not rounded to the nearest pound.
* Bridging file layout: HMRC publishes none; each bridging tool maps the cells
  it reads.

Credits
=======

Odoo Mates, odoomates@gmail.com
