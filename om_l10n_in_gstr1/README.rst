=======================
India - GSTR-1 Return
=======================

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

Where
=====

Accounting > Reporting > India > GSTR-1.

File format
===========

The layout follows the public GSTR-1 JSON of the GST system and the sheets of
the offline tool template. Not confirmed against a published sample, check
with the offline tool before the first upload:

* the ``version`` key (system parameter ``om_l10n_in_gstr1.json_version``,
  default ``GST3.2.3``) and ``hash``;
* the return period of a quarterly return (``fp`` = last month of the
  quarter);
* the HSN split keys ``hsn_b2b`` and ``hsn_b2c``, exports reported in the B2C
  HSN table and nil rated / exempt supplies in the HSN summary;
* ``typ`` (``OE``/``E``) of B2CS rows;
* the e-commerce GSTIN taken from the Reseller (E-Commerce) of the invoice.

Not covered: amendments (B2BA, B2CLA...), tables 14 and 15 (supplies through
e-commerce operators), the IFF of the first two months of a QRMP quarter.

Credits
=======

Odoo Mates, odoomates@gmail.com
