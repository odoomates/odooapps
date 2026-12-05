==============================
India - GSTR-2B Reconciliation
==============================

Reconcile the GSTR-2B statement of the GST portal with your posted vendor
bills and credit notes, per return period and GSTIN, on top of the Indian
localization of Odoo Community (``l10n_in``).

* **Import** the GSTR-2B downloaded from the GST portal, as JSON or as Excel:
  B2B, B2BA, CDNR, CDNRA, ISD, ISDA, IMPG and IMPGSEZ documents with the
  supplier GSTIN, number, date, taxable value, IGST, CGST, SGST, cess, place
  of supply, reverse charge, ITC availability and reason, supplier period and
  filing date. The GSTIN and the period of the file are checked.
* **Match** every document with a vendor bill (or a vendor credit note for a
  credit note): GSTIN + document number (normalised: case, separators and
  leading zeros do not matter) + date + taxable value + tax amounts, with an
  amount tolerance and a date tolerance in days. Amended documents are also
  looked for under their original number. Bills of imports are found by the
  bill of entry number in their reference.
* **Statuses**: Matched, Partly Matched (amount, date or number differences,
  named on the line), Missing in Books, Missing in 2B, ITC Not Available (as
  flagged in the GSTR-2B) and Reverse Charge.
* **Suggestions**: bills of the supplier with a close number (prefix or year
  added or dropped) or the same date and amounts are proposed, never matched
  on their own. Match and unmatch by hand; manual matches are kept when the
  period is reconciled again or the GSTR-2B imported again.
* **IMS** (Invoice Management System): an action per document (Accepted,
  Rejected, Pending), proposed from the reconciliation, editable in the list
  and exported to Excel or JSON for the portal. Actions are kept when the
  GSTR-2B is imported again.
* **ITC claim period** on the vendor bills: set to the period when the
  reconciliation is marked as done (matched documents with ITC available,
  not rejected in the IMS; partly matched ones as an option), cleared again
  by "Reset to Draft".
* **Carry forward**: bills of earlier periods not claimed yet are looked for in
  the next GSTR-2B and listed as missing until the supplier reports them.
* **Vendor follow-up**: one line per vendor with its bills missing in the
  GSTR-2B and its documents with differences, sent by email with a template.
* **Summary** of the period: documents and tax per status, tax in the GSTR-2B
  and in the books, analysis by pivot and graph.

Where
=====

Accounting > Reporting > GSTR-2B (India): Reconciliations, Documents, Vendor
Follow-up. The ITC claim period is on the Other Info tab of a vendor bill, with
the "ITC Not Claimed" filter in the bills list.

Notes
=====

* The GSTIN of the supplier is the Tax ID of the vendor; the document number
  is the bill reference.
* A company with branches files per GSTIN: the reconciliation takes the bills
  of the company and of its branches under the same GSTIN.
* A bill matched by a reconciliation is not matched again by another one.
* The JSON keys of amended ISD documents and the layout of the IMS JSON file
  follow the public GSTN descriptions; check the IMS file against the portal
  before uploading it. The Excel export is always available.

Credits
=======

Odoo Mates, odoomates@gmail.com
