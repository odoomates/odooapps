========================
India - GSTR-3B Return
========================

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

Where
=====

Accounting > Reporting > India > GSTR-3B.

Notes
=====

* A blocked credit (section 17(5)) is a purchase tax that keeps its IGST,
  CGST, SGST or cess tag and also carries the NON ITC tag: it is counted in
  4(A) and reversed in 4(B)(1).
* Not confirmed against a published sample, check before the first upload:
  the ``ty`` codes of 4(D) (``RUL`` for 4(D)(1), ``OTH`` for 4(D)(2)) since the
  table was renamed, and outward supplies under reverse charge reported in
  3.1(c).
* Interest and late fee (table 5.1) and the payment itself (6.1) are done on
  the portal.

Credits
=======

Odoo Mates, odoomates@gmail.com
