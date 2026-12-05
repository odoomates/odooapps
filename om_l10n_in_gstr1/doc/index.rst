==============================
India - GSTR-1: user guide
==============================

Before the first return
=======================

* The company has its GSTIN (Tax ID), its state and the GST registration of
  the Indian localization (Settings > Accounting > Indian Localization).
* Customers: GSTIN, state and GST treatment (regular, composition, SEZ,
  deemed export, UIN holder, unregistered, consumer, overseas).
* Products: HSN/SAC code; units: GST UQC.
* Exports: shipping bill number and date and port code on the invoice.

Compute the return
==================

Accounting > Reporting > India > GSTR-1 > New:

1. Choose Monthly or Quarterly (QRMP) and the first day of the period.
2. Click **Compute**: the invoices, credit notes and debit notes posted in
   the period (by accounting date) fill the tables. The Summary tab gives the
   totals per table.
3. Open a table to look at the lines. A line can be changed in place, or added
   (advances received and adjusted are entered by hand in AT and ATADJ: the
   tax follows the rate and the place of supply). The icon at the end of a line
   opens its invoices.
4. Read the **Checks** tab: errors (red) must be fixed before the files can be
   created; warnings (orange) should be looked at.
5. **Compute Again** after fixing the invoices: lines edited by hand are kept.

Files and filing
================

* **Create JSON and Excel**: the JSON for the GST offline tool or the portal
  (Returns > GSTR-1 > Prepare offline > Upload) and the Excel of the offline
  tool template.
* After filing on the portal, give the **ARN** and the **filing date** and
  click **Mark as Filed**: the return is locked. An accounting administrator
  can reset it to draft.
