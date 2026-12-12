===========================
Chile - F29 Monthly Records
===========================

User guide of ``om_l10n_cl_f29`` for Odoo 20.

1. Set up
=========

Settings > Accounting > Tax Returns: "Chile: PPM Rate" is the rate of the monthly provisional payment of the company
(code 115). Accounting > F29 > UTM Values: enter the UTM of each month as published by the SII (needed to update the
credit carried forward).

2. Prepare the F29
==================

Accounting > F29 > F29 Returns > New: choose the month and click Compute. The return shows:

* the lines of the Chilean tax report of Odoo Community (Tax Report tab);
* the F29 codes (F29 Codes tab): number of documents and amount per code, built from the posted documents of the
  month and their document types; the VAT of a purchase is placed by the tax grid of its tax (business, supermarket,
  common use, non-recoverable, fixed asset), or by the purchase type of the RCV when the RCV module is installed;
* the common-use VAT: credited in the proportion of taxed sales (exports included) in the sales from January to the
  end of the month; tick "Proportion Entered by Hand" to keep your own proportion;
* the credit carried forward (504): code 77 of the F29 of the month before, times the UTM of the month divided by the
  UTM of the month before;
* code 151 (withholding on fees) and the PPM (563 x 115 = 62);
* the totals 538, 537, 89 or 77 and 91.

A code changed by hand keeps its amount when the F29 is computed again ("Edited"); the totals follow. Reset to
Computed gives back the computed amount.

3. Checks and filing
====================

Checks compare the VAT of the sales documents with the VAT debit of the tax report, ask for the UTM values when a
credit is carried forward, warn when the F29 of the month before or the PPM rate is missing, list the credit and debit
notes that correct an earlier period and the documents without a document type, and (with the RCV module) the
documents of the register that do not match the books. Print the PDF or Excel, enter the figures on the SII site,
then File with the folio the SII gives. The F29 is due by the 20th of the next month (online filers with electronic
invoices).
