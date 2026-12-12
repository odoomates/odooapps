=========================================
Chile - Purchase and Sales Register (RCV)
=========================================

Import the Registro de Compras y Ventas (RCV) downloaded from the SII and
reconcile it with the posted documents of Odoo 20 Community with the Chilean
localization (``l10n_cl``). This module is in beta.

Features
========

* **Import** of the CSV files of the SII ("Descargar Detalles"): purchases
  by state (registered, pending, claimed, not included) and sales, columns
  found by their names; importing again updates the lines, never doubles them.
* **Matching key**: issuer RUT, document type code and folio. Net, exempt,
  VAT and total amounts are compared as a check: a difference is flagged, the
  document stays matched.
* **Only in the SII / only in the books** lists for the month (boletas de
  honorarios, which the SII keeps in their own register, are not listed as
  missing).
* **Pending purchases**: the 8 days to accept or claim count from the SII
  reception date, with the deadline and a warning when it is near or passed.
* **Purchase type** of the register (business, fixed asset, common-use VAT,
  non-recoverable VAT, supermarket) used by the F29 module when installed.
* **Sales** with the monthly boleta summaries compared with the boletas of
  the month.
* The SII reception date is written on the matched documents.

UNCONFIRMED: the column names are those of files seen in practice; no
published SII specification of the download was found. Send us a file
(personal data removed) if yours is not read.

Credits
=======

Odoo Mates, odoomates@gmail.com
