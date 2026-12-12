==========================================
OHADA - Financial Statements (SYSCOHADA)
==========================================

The financial statements of the revised SYSCOHADA (normal system) on top of the
OHADA localization of Odoo Community (``l10n_syscohada`` and the country
modules built on it), for the 17 OHADA member states, on screen, in PDF and in
Excel, with the REF and the note number of each line and the year N-1:

* **Bilan**: assets with gross, depreciation and impairment, and net amounts
  (AD to BZ: intangible assets, property, plant and equipment, advances on
  fixed assets, financial assets, current assets outside ordinary activities,
  inventories, suppliers advances, customers, other receivables, marketable
  securities, items for collection, banks and cash, translation differences),
  equity and liabilities (CA to DZ: capital, premiums, revaluation
  differences, reserves, retained earnings, net result, investment grants,
  regulated provisions, financial debts, lease liabilities, provisions,
  current liabilities, bank credits), at a date and at the end of the
  previous fiscal year.
* **Compte de résultat** with the intermediate balances in cascade: gross
  margin on goods (XA), turnover (XB), value added (XC), gross operating
  surplus (XD), operating result (XE), financial result (XF), result of
  ordinary activities (XG), result outside ordinary activities (XH) and net
  result (XI), lines TA to RS.
* **Tableau des flux de trésorerie (TFT)**: net cash at the start (ZA), the
  self-financing capacity (CAFG, FA), the changes in working capital (FB to
  FE), investing (FF to FJ), equity financing (FK to FN), external financing
  (FO to FQ), the change in net cash (ZG) and the net cash at the end (ZH),
  which ties to the cash of the Bilan.
* **Notes**: fixed assets (3A gross values, 3C depreciation: opening,
  increases, decreases, closing), receivables and payables by maturity (up to
  one year, one to two years, more than two years), items outside ordinary
  activities (class 8: disposals, other HAO items, profit-sharing, income tax)
  account by account.

Every account lands on its line by the SYSCOHADA account it was created from,
or by the prefix of its code. The accounts that change side with their balance
go to the assets when in debit and to the liabilities when in credit: a bank
account in overdraft is a short-term bank credit (DR), a customer who paid
too much an advance received (DI), a supplier paid in advance an advance paid
(BH), customers and suppliers partner by partner. The income and expenses of
the fiscal year are the net result (CJ), those of earlier years not allocated
yet the retained earnings (CH). The assets equal the liabilities, the net
result of the Bilan is the XI of the Compte de résultat, and the TFT ends on
the net cash of the Bilan.

Accounts with codes of their own are listed in a notice above the reports;
map them, one by one or by code prefix, in Accounting > Configuration > OHADA
> Statement Mapping ("Add Unmapped Accounts" fills the list to check).

Click a line to unfold its accounts, a figure to open its journal items.

Where
=====

* Accounting > Reporting > OHADA: Balance Sheet (Bilan), Income Statement
  (Compte de résultat), Cash Flow Statement (TFT), Notes. The reports also
  appear in the report switcher of the dynamic reports, in the OHADA section.
* Accounting > Configuration > OHADA > Statement Mapping.

Companies
=========

The reports cover the companies selected in the company switcher that keep
their books on a SYSCOHADA chart of accounts (``syscohada`` or the chart of
one of the 17 country modules), with their branches; the other companies are
left out with a notice.

Not in this version
===================

* Entities on the SYSCEBNL chart (non-profit entities): they get a notice,
  their statements are planned.
* The système minimal de trésorerie (SMT): planned next.
* The other notes of the model (1, 2, 3B, 3D to 36), the DSF tables and
  Spanish or Portuguese labels.

To check with your accountant
=============================

The lines, REF codes and notes follow the model statements of the revised
SYSCOHADA. Which accounts each line takes is our reading of the revised chart
of accounts and is not confirmed yet by the official tables of correspondence
between lines and accounts, nor by a local accountant; the same holds for the
cash flow statement: which flows we take as non-cash items in the CAFG
(depreciation, provisions, book value of disposals), how acquisitions paid
later and leases are shown, and which disposals are recognised (entries using
the 81 accounts). Feedback is welcome.

Dependencies
============

* ``l10n_syscohada``: the SYSCOHADA charts of accounts.
* ``om_dynamic_reports``: the report engine (screen, drill-down, PDF, Excel),
  the companies of the switcher and the shared accounting helpers.

Credits
=======

Odoo Mates, odoomates@gmail.com
