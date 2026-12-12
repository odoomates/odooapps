================================================================
France - Financial Statements (Bilan, Compte de résultat, CA3)
================================================================

The French financial statements on top of the French localization of Odoo
Community (``l10n_fr_account``), in the layout of the Plan Comptable Général
(ANC regulation 2014-03, basic system), on screen and in PDF:

* **Bilan**: assets with gross, depreciation and impairment, and net amounts
  (fixed assets intangible, tangible and financial; inventories; trade and
  other receivables; marketable securities; cash; prepaid expenses), equity
  and liabilities (capital, reserves, retained earnings, profit or loss of the
  year; provisions; borrowings and financial debts; trade payables; tax and
  social security liabilities; other liabilities; deferred income), at a date
  and at the end of the previous fiscal year.
* **Compte de résultat** by nature: operating income and expenses and the
  operating result, financial result, current result before tax, exceptional
  result, employee profit-sharing, income tax and the profit or loss, for the
  period and the same period one year earlier.
* **CA3**: the lines of the 3310-CA3 VAT return (taxable operations, bases and
  VAT per rate 20 %, 10 %, 5.5 % and 2.1 %, deductible VAT on fixed assets and
  on other goods and services, VAT credit or VAT due), with the figures of the
  French tax grids of the localization, in whole euros. A help to fill the
  official form: nothing is filed.

Every account lands on its line by the prefix of its code. The accounts that
change side with their balance go to the assets when in debit and to the
liabilities when in credit: a bank account in overdraft is a bank debt, a
customer who paid too much is another liability, a supplier paid in advance
another receivable (customers and suppliers partner by partner). The income
and expenses of the fiscal year are the profit or loss of the year in the
Bilan, those of earlier years not allocated yet the retained earnings: the
assets equal the liabilities and the result of the Bilan is the result of the
Compte de résultat.

Click a line to unfold its accounts, a figure to open its journal items.

Where
=====

Accounting > Reporting > France: Balance Sheet (Bilan), Income Statement
(Compte de résultat), VAT Return (CA3). The reports also appear in the report
switcher of the dynamic reports, in the France section.

Companies
=========

The Bilan and the Compte de résultat cover the companies selected in the
company switcher that keep their books on a French chart of accounts (the
charts of ``l10n_fr_account``), with their branches; the other companies are
left out with a notice. The CA3 is the return of the active company and its
branches. A company without a French chart of accounts gets a notice instead
of figures.

Dependencies
============

* ``l10n_fr_account``: the French charts of accounts and tax grids.
* ``om_dynamic_reports``: the report engine (screen, drill-down, PDF, Excel),
  the companies of the switcher and the shared accounting helpers.

Credits
=======

Odoo Mates, odoomates@gmail.com
