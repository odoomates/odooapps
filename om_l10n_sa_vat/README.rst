==============================
Saudi Arabia - VAT Return
==============================

The VAT return of a Saudi company per period, on top of the Saudi localization
of Odoo Community (``l10n_sa``), in the layout of the current ZATCA form:

* boxes 1, 1.2 and 2 to 16 with the columns **Amount**, **Adjustment** and
  **VAT Amount**, read from the tax grids of the VAT Return of ``l10n_sa``
  (same journal items, drill-down to them);
* **box 1.2**: standard rated sales to customers in the partner tag
  "Government entity (Saudi)";
* **Adjustment column**: credit and debit notes of an invoice of an already
  filed period move there by themselves; adjustments with a reason (bad debt
  relief and recovery, apportionment true-up, capital assets, input VAT not
  deductible, corrections) are entered on the return;
* **reverse charge** (box 9): the VAT shows once as input VAT and is added to
  the VAT due (box 13), as the ZATCA form does: it nets to zero when fully
  deductible;
* **box 14**: corrections of earlier periods below SAR 15,000; above, the
  return of that period must be amended (refused here);
* **box 15**: the credit of the previous filed return, unless a refund was
  asked;
* monthly or quarterly periods, due date at the end of the next month;
* figures changed by hand are kept when the return is computed again;
* **checks before filing**: customer VAT number missing, simplified invoice to
  a business above SAR 1,000, credit/debit notes without original or reason or
  issued late, export without a foreign address, reverse charge on a Saudi
  vendor, import without the customs VAT or the declaration number, taxes in
  no box, foreign currency documents, invoices not cleared or reported to
  ZATCA (when ``l10n_sa_edi`` is installed: its state is only read), documents
  entered in a filed period after filing;
* **Draft / Filed** with the ZATCA reference and date; filing opens the Tax
  Closing of the period (core tax lock date);
* Excel working paper (the return, the journal items of every box, the
  adjustments and the checks), PDF with the corrections of box 14, and a
  sales and purchase listing for a VAT audit.

Built on the shared Tax Return frame (``om_account_tax_return``: periods,
figures changed by hand, adjustments, checks, filing, Tax Closing, Excel and
PDF) and GCC - Accounting Base (``om_l10n_gcc``: due date): this module gives
the boxes of the ZATCA form, box 1.2, the reverse charge in box 13, the
corrections of box 14, the credit of box 15 and the Saudi checks.

Where
=====

Accounting > Reporting > Saudi Arabia > VAT Return, VAT Checks, VAT Audit
Listing.

Limits and points not confirmed
===============================

* The ZATCA portal takes the boxes by manual entry; no upload file layout is
  published: the Excel file is a working paper.
* Box 1.2 (government entities): scope and start date seen in ZATCA's May 2026
  retail guideline table only.
* A part of the reverse charge VAT that is not deductible is entered as a
  negative adjustment of box 9's VAT on the return; on the portal, follow the
  sign the form asks for.
* Real estate transaction tax, excise and special schemes are not in this
  module.

Credits
=======

Odoo Mates, odoomates@gmail.com
