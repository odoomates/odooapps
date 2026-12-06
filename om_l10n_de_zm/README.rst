====================================================
Germany - EC Sales List (Zusammenfassende Meldung)
====================================================

The German EC sales list (Zusammenfassende Meldung, § 18a UStG) on top of the
German localization of Odoo Community (``l10n_de``), built on the shared
**Tax Returns** module (``om_account_tax_return``).

Features
========

* **Reports per company, month or quarter**, due on the 25th day after the
  period (after a weekend the next working day).
* **One line per customer VAT ID and type**: intra-Community supplies (L,
  grid 41), other services of § 3a (2) UStG (S, grid 21) and triangular
  transactions as first customer (D, grid 42), in whole euros, credit notes
  deducted. The country code is the prefix of the VAT ID (Greece: EL).
* Adjustments and figures changed by hand kept when computed again; the
  journal items of each customer.
* **Checks**: VAT ID missing, German or not of the EU, Northern Ireland (XI)
  for goods only, negative amounts, the 50,000 EUR limit of quarterly filing,
  the lines against the grids 41, 21 and 42 of the books, plus the checks of
  the Tax Returns module.
* **CSV file of the BZSt online portal** (ElsterOnline import): version line,
  header, ``country code,VAT ID,amount,type`` lines, ISO-8859-15, 1,000 lines
  per file (several files in a ZIP); PDF and Excel working papers.
* **Filing** with the transfer ticket of the portal.

Where
=====

Accounting > Reporting > Germany: EC Sales Lists (ZM), ZM Checks. Settings:
Accounting > Tax Returns > EC Sales List Period.

Not confirmed yet
=================

* The CSV version line (``#v1.0``): the current version is published in the
  online help of the portal only.
* The cents are dropped, not rounded.

Credits
=======

Odoo Mates, odoomates@gmail.com
