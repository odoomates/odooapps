==============================================
India - GST Returns (GSTR-1, GSTR-3B, GSTR-2B)
==============================================

GSTR-1
======

Before the first return (GSTR-1)
--------------------------------

* The company has its GSTIN (Tax ID), its state and the GST registration of
  the Indian localization (Settings > Accounting > Indian Localization).
* Customers: GSTIN, state and GST treatment (regular, composition, SEZ,
  deemed export, UIN holder, unregistered, consumer, overseas).
* Products: HSN/SAC code; units: GST UQC.
* Exports: shipping bill number and date and port code on the invoice.

Compute the return (GSTR-1)
---------------------------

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

Files and filing (GSTR-1)
-------------------------

* **Create JSON and Excel**: the JSON for the GST offline tool or the portal
  (Returns > GSTR-1 > Prepare offline > Upload) and the Excel of the offline
  tool template.
* After filing on the portal, give the **ARN** and the **filing date** and
  click **Mark as Filed**: the return is locked. An accounting administrator
  can reset it to draft.


GSTR-3B
=======

Compute the return (GSTR-3B)
----------------------------

Accounting > Reporting > India > GSTR-3B > New:

1. Choose Monthly or Quarterly and the first day of the period.
2. Click **Compute**: the posted journal items of the sales and purchase
   journals fill tables 3.1, 3.1.1, 3.2, 4 and 5.
3. Change a figure in place when the books do not hold it (ISD credit,
   reversals under rules 42 and 43, ineligible credit): write a note; the
   figure of the books stays next to it and the undo icon brings it back.
4. **6.1 Tax Payable** shows the expected set-off of the ITC and the cash to
   pay. **GSTR-1 Comparison** puts the GSTR-1 liability next to 3.1: every
   difference is shown in red.
5. **Compute Again** after fixing the books: edited figures are kept.

Files and filing (GSTR-3B)
--------------------------

* **Create JSON and Excel** gives the JSON for the GST offline tool or the
  portal and an Excel copy of the return.
* After filing, give the **ARN** and the **filing date** and click **Mark as
  Filed**: the return is locked.


GSTR-2B
=======

Before you start (GSTR-2B)
--------------------------

* Vendors: the GSTIN in the Tax ID field.
* Vendor bills and credit notes: the supplier's document number in the bill
  reference, the supplier's document date as bill date. For imports, the bill
  of entry number in the reference of the bill of the customs duty and IGST.

Reconcile a period (GSTR-2B)
----------------------------

Accounting > Reporting > GSTR-2B (India) > Reconciliations > New:

1. Choose the month, the year and the GSTIN (the company's by default).
2. On the GST portal, open Returns Dashboard > GSTR-2B for the period and
   download the JSON (or the Excel) file.
3. Click **Import GSTR-2B** and upload the file. Every document of the file is
   matched with your bills; your bills of the period (and the earlier ones
   not claimed yet, from the "Bills From" date of the Settings tab) that are
   not in the file are listed as Missing in 2B.
4. Read the **Summary**: the documents and the tax per status. Click a status
   to see its documents.

Fix the differences (GSTR-2B)
-----------------------------

* **Partly Matched**: the differences are named (taxable value, IGST, CGST,
  SGST, cess, date, number). Correct the bill, or ask the supplier to amend
  its return. The tolerances are in the Settings tab.
* **Missing in Books**: post the bill, or use **Match** to pick it when its
  number was typed differently; the suggestions are proposed first.
* **Missing in 2B**: the supplier has not reported the bill yet. Use the
  **Vendor Follow-up** to send the list by email. The bill is looked for again
  next month.
* **Unmatch** a wrong match: the document stays unmatched when the period is
  reconciled again.
* **Reconcile** again after changing bills: manual matches are kept.

IMS actions (GSTR-2B)
---------------------

* **Propose IMS Actions**: Accepted for matched documents, Pending for the
  others. Change any action in the Documents list (Accept, Reject, Pending).
* **IMS Excel** / **IMS JSON**: the documents with an action, in a file to
  act on the portal.
* Documents under reverse charge, ISD documents and imports take no IMS action.

Close the period (GSTR-2B)
--------------------------

**Mark as Done** sets the ITC claim period on the bills of the matched
documents with ITC available that are not rejected (partly matched ones too
when "Claim Partly Matched" is ticked). **Reset to Draft** clears the claim
periods set by this reconciliation.
