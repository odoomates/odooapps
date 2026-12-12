==============================
Chile - Honorarios Withholding
==============================

The second category withholding a Chilean company makes on the boletas de
honorarios it receives, on the Chilean localization of Odoo 20 Community
(``l10n_cl``). This module is in beta.

Features
========

* **Rate of the year of the bill**: Ley 21.133 raises the withholding every
  January (14.5 % in 2025, 15.25 % in 2026, 16 % in 2027, 17 % from 2028). The
  2027 and 2028 taxes are added next to those of ``l10n_cl`` (same tax group,
  account 210740 and tax grids), for new and existing Chilean companies; the
  existing taxes are not touched.
* **Draft bills follow their date**: a draft vendor bill carrying the
  withholding tax of any year gets the tax of the year of its bill date (a
  credit note of a bill keeps the year of the bill). Posted bills are never
  changed.
* **Honorarios Withholding register**: one row per posted document with the
  withholding (electronic, paper and third-party boletas), fees and amount
  withheld; the month total is F29 code 151.
* **DJ 1879 data**: the yearly summary per provider (RUT, name, fees, amount
  withheld, amount withheld updated with the SII factors, months with fees,
  amount per month), with Excel and CSV export. The update factors of the SII
  are entered by month.

The DJ 1879 file is a working paper to fill in the sworn statement on the SII
site: its column order is ours, not an SII import layout. Directors' fees
(article 48) and the 3 % loan withholding are not included.

UNCONFIRMED: the 2027 and 2028 rates are taken from the SII instructions of
the DJ 1879 (tax year 2026) as published; check them against the SII when the
year starts.

Credits
=======

Odoo Mates, odoomates@gmail.com
