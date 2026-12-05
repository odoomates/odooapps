==============================================
India - GST Returns (GSTR-1, GSTR-3B, GSTR-2B)
==============================================

The GST returns of India in one module: GSTR-1 and GSTR-3B computed from
the books with the JSON for the GST portal, and the GSTR-2B reconciliation
with the vendor bills.

GSTR-1
======

The GSTR-1 return of outward supplies of India, computed from the posted
invoices, credit notes and debit notes of the Indian localization of Odoo
Community (``l10n_in``), per month or per quarter (QRMP) and per GSTIN.

* **Period and GSTIN**: monthly or quarterly; the company and its branches
  that have no GSTIN of their own (or the same GSTIN) are in one return.
* **Sections**: B2B (with reverse charge, SEZ with and without payment of
  tax, deemed export), B2CL, B2CS by place of supply and rate (credit notes
  netted), CDNR, CDNUR, EXP (with and without payment of tax, shipping bill
  and port code of the invoice), AT and ATADJ (advances, entered by hand),
  nil rated / exempt / non-GST supplies, HSN summary split into B2B and B2C,
  documents issued (table 13: invoices, debit notes and credit notes by
  series, cancelled documents counted).
* **From the books**: the GSTR section that the Indian localization sets on
  each journal item decides the table; the taxes come from the tax items
  (IGST, CGST, SGST, cess tags), split by rate.
* **Editable**: every line can be changed or added; edited lines are kept
  when the return is computed again. Each line opens its invoices.
* **Checks**: GSTIN format and check digit, GSTIN state code against the
  company state, place of supply against the taxes (CGST/SGST inside the
  state, IGST between states), invoice numbers (16 characters), HSN/SAC length
  by the turnover setting of the company, shipping bill and port of exports,
  missing data. Errors block the files.
* **Files**: the JSON of the GST offline tool / portal upload and an Excel
  workbook with the sheets of the offline tool template.
* **Draft and Filed**: a filed return keeps its ARN and filing date and is
  locked.

Where (GSTR-1)
--------------

Accounting > Reporting > India > GSTR-1.

File format (GSTR-1)
--------------------

The layout follows the public GSTR-1 JSON of the GST system and the sheets of
the offline tool template. Not confirmed against a published sample, check
with the offline tool before the first upload:

* the ``version`` key (system parameter ``om_l10n_in_gst.json_version``,
  default ``GST3.2.3``) and ``hash``;
* the return period of a quarterly return (``fp`` = last month of the
  quarter);
* the HSN split keys ``hsn_b2b`` and ``hsn_b2c``, exports reported in the B2C
  HSN table and nil rated / exempt supplies in the HSN summary;
* ``typ`` (``OE``/``E``) of B2CS rows;
* the e-commerce GSTIN taken from the Reseller (E-Commerce) of the invoice.

Not covered: amendments (B2BA, B2CLA...), tables 14 and 15 (supplies through
e-commerce operators), the IFF of the first two months of a QRMP quarter.


GSTR-3B
=======

The GSTR-3B summary return of India, computed from the posted journal items
of the Indian localization of Odoo Community (``l10n_in``) by their GSTR
section and tax tags, per month or per quarter and per GSTIN, compared with
the GSTR-1 liability.

* **3.1**: (a) outward taxable supplies, (b) zero rated (exports and SEZ),
  (c) nil rated and exempt (with the supplies on which the recipient pays
  under reverse charge, value only), (d) inward supplies liable to reverse
  charge (reverse charge purchases and import of services), (e) non-GST.
* **3.1.1**: supplies notified under section 9(5) (e-commerce operators).
* **3.2**: inter-state supplies to unregistered persons, composition taxable
  persons and UIN holders, by place of supply.
* **4**: ITC available by type (import of goods, import of services, reverse
  charge, ISD, all other), reversed (taxes tagged NON ITC go to 4(B)(1),
  Other NON ITC to 4(B)(2)), net ITC, other details (4(D), entered by hand).
* **5**: exempt, nil rated, composition and non-GST inward supplies, inter
  and intra-state.
* **6.1**: an estimate of the tax payable, set off with the ITC in the order of
  the CGST Act (IGST credit first) and the rest in cash; reverse charge in cash.
* **Comparison**: GSTR-1 liability (from the GSTR-1 return of the period, or
  computed from the books) against 3.1, with the differences.
* **Editable** figures with a note per line; the figures of the books stay
  next to them and edited figures are kept when the return is computed again.
* **Files**: JSON of the GST offline tool / portal and Excel. **Draft and
  Filed** with the ARN and the filing date.

Where (GSTR-3B)
---------------

Accounting > Reporting > India > GSTR-3B.

Notes (GSTR-3B)
---------------

* A blocked credit (section 17(5)) is a purchase tax that keeps its IGST,
  CGST, SGST or cess tag and also carries the NON ITC tag: it is counted in
  4(A) and reversed in 4(B)(1).
* Not confirmed against a published sample, check before the first upload:
  the ``ty`` codes of 4(D) (``RUL`` for 4(D)(1), ``OTH`` for 4(D)(2)) since the
  table was renamed, and outward supplies under reverse charge reported in
  3.1(c).
* Interest and late fee (table 5.1) and the payment itself (6.1) are done on
  the portal.


GSTR-2B
=======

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

Where (GSTR-2B)
---------------

Accounting > Reporting > GSTR-2B (India): Reconciliations, Documents, Vendor
Follow-up. The ITC claim period is on the Other Info tab of a vendor bill, with
the "ITC Not Claimed" filter in the bills list.

Notes (GSTR-2B)
---------------

* The GSTIN of the supplier is the Tax ID of the vendor; the document number
  is the bill reference.
* A company with branches files per GSTIN: the reconciliation takes the bills
  of the company and of its branches under the same GSTIN.
* A bill matched by a reconciliation is not matched again by another one.
* The JSON keys of amended ISD documents and the layout of the IMS JSON file
  follow the public GSTN descriptions; check the IMS file against the portal
  before uploading it. The Excel export is always available.

Credits
-------

Odoo Mates, odoomates@gmail.com
