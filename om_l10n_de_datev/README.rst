=======================
Germany - DATEV Export
=======================

The DATEV export for German tax advisers on top of the German localization of
Odoo Community (``l10n_de``): the posted journal entries, the customers and
vendors and the accounts in the DATEV format (EXTF), for the import into DATEV
Rechnungswesen.

Features
========

* **Buchungsstapel** (category 21, format version 13): one row per
  counterpart, account and contra account from the entry, the DATEV tax key
  (BU-Schlüssel) from the field ``l10n_de_datev_code`` of the taxes of Odoo
  Community, the open item key in Belegfeld 1, the EU VAT ID of the customer,
  amounts in euros, one batch per month, at most 99,999 rows per file.
* **DATEV automatic accounts**: bookings on them exported gross without a tax
  key, or with tax key 40 when Odoo booked no tax.
* **Debitoren/Kreditoren** (category 16): one personal account per customer
  and vendor (10000-69999 and 70000-99999 for a four-digit chart), kept on the
  partner, with name, address, VAT ID and bank account.
* **Kontenbeschriftungen** (category 20): the labels of the accounts used (or
  of all accounts).
* **Checks before download**: field types and lengths of the DATEV format
  description, consultant and client numbers, account length, accounts too
  long for it, drafts in the period; a period up to the lock date
  only by default (GoBD), locked batches (Festschreibung) only for locked
  periods.
* Windows-1252 (DATEV default) or UTF-8 with byte order mark; several files in
  a ZIP.

Where
=====

Accounting > Reporting > Germany > DATEV Export. Settings: Accounting > DATEV.
Partner: Accounting tab, DATEV customer and vendor accounts.

Credits
=======

Odoo Mates, odoomates@gmail.com
