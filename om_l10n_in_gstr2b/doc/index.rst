=========================================
India - GSTR-2B Reconciliation: user guide
=========================================

Before you start
================

* Vendors: the GSTIN in the Tax ID field.
* Vendor bills and credit notes: the supplier's document number in the bill
  reference, the supplier's document date as bill date. For imports, the bill
  of entry number in the reference of the bill of the customs duty and IGST.

Reconcile a period
==================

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

Fix the differences
===================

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

IMS actions
===========

* **Propose IMS Actions**: Accepted for matched documents, Pending for the
  others. Change any action in the Documents list (Accept, Reject, Pending).
* **IMS Excel** / **IMS JSON**: the documents with an action, in a file to
  act on the portal.
* Documents under reverse charge, ISD documents and imports take no IMS action.

Close the period
================

**Mark as Done** sets the ITC claim period on the bills of the matched
documents with ITC available that are not rejected (partly matched ones too
when "Claim Partly Matched" is ticked). **Reset to Draft** clears the claim
periods set by this reconciliation.
