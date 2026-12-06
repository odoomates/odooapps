======================
UAE - VAT 201 Return
======================

The VAT 201 return of the United Arab Emirates, computed from the VAT201 tax
report of the UAE localization of Odoo Community (``l10n_ae``), per company
and tax period.

The return is built on the shared **Tax Returns** module
(``om_account_tax_return``: periods, compute, checks, filing, Excel and PDF)
and the **GCC - Accounting Base** (``om_l10n_gcc``): this module adds the
VAT 201 boxes, the UAE checks, the adjustments and the FTA Audit File.

* **Boxes 1 to 14**: standard rated supplies per emirate (1a to 1g), tax
  refunds to tourists (2), reverse charge (3), zero rated (4), exempt (5),
  imports (6), adjustments to imports (7), totals (8), standard rated
  expenses (9), reverse charge on expenses (10), totals (11), due,
  recoverable and payable tax (12 to 14). The entries of the branches are
  included; every box opens its journal items.
* **Tax periods**: monthly or quarterly, following the stagger given by the
  FTA (Accounting settings: the month in which a quarter starts). The due
  date is the 28th day after the end of the period.
* **Adjustments** of boxes 1 (per emirate), 7 and 9, with a reason and a
  description, dated in their tax period. They are the report values of Odoo
  (``account.report.external.value``) that the VAT201 tax report itself reads:
  no separate field.
* **Checks** before filing: TRN of the company and format of the customers'
  TRN, emirate of the customer against the box, foreign customers with an
  emirate tax, address on full tax invoices above AED 10,000, reverse charge
  on bills of UAE suppliers, imports without a customs declaration number,
  credit notes without their invoice, taxes that reach no box, drafts dated in
  the period, excess recoverable tax carried forward for more than five years.
* **Draft and Filed** with the FTA reference and the filing date. Filing needs
  the Tax Closing of the period (closing entry and tax lock date of the
  Odoo Mates financial reports): there is no second lock. A filed return and
  its adjustments cannot change; an accounting administrator can reset it.
* **Exports**: Excel working paper (boxes, transactions per box, adjustments,
  checks) and PDF of the return. **FTA Audit File** (FAF) of any period:
  company information, purchase listing, supply listing and general ledger
  with their totals, in a CSV file.
* **TRN**: a warning on the contact form when the TRN of a UAE contact is not
  15 digits (never a blocking check).

Where
=====

Accounting > Reporting > UAE: VAT 201 Returns, VAT Checks, FTA Audit File,
VAT 201 Adjustments. Settings: Accounting > Settings > Tax Returns > Tax
Periods (monthly or quarterly for the VAT 201 return).

Not confirmed by an official source
===================================

* **EmaraTax**: no upload file format of the VAT 201 return was found; the
  boxes are typed on the portal. The Excel file is a working paper, not an
  upload file.
* **FTA Audit File**: the FTA specification could not be read. Table and
  column names follow the public descriptions of the FAF (version 1.0.0);
  the file type (CSV, TXT or XML), the separator, the date format and the tax
  codes (SR, ZR, EX, RC, IM, TR, OS) may differ from what the FTA asks for.
  The VAT of a line is computed from its taxes (it may differ by rounding from
  the tax lines of the entry).
* **TRN**: taken as 15 digits; no check digit is known publicly.
* **Adjustment reasons**: which box each reason belongs to follows secondary
  guides of the VAT 201 form.
* The emirate of box 1 is checked against the customer's address; whether
  the FTA expects the place of the establishment making the supply instead is
  an open question.

Credits
=======

Odoo Mates, odoomates@gmail.com
