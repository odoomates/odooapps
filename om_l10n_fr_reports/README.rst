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
  period and the same period one year earlier. The fiscal years beginning on
  or after 1 January 2025 follow the reform of the PCG (ANC regulation
  2022-06, see below).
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

PCG reform (ANC regulation 2022-06)
===================================

The Compte de résultat of a fiscal year beginning on or after 1 January 2025
uses the layout of the reform; the fiscal year before it is shown in the same
layout, as the comparative of the first year asks. The earlier fiscal years
keep the layout of regulation 2014-03 unchanged. The layout follows the fiscal
year of the start of the report period.

* Disposals of fixed assets are operating items: proceeds 757 in other income,
  book value 657 in other expenses (formerly 775 and 675, exceptional).
* Investment grants released to profit or loss: 747, with the operating grants
  (formerly 777, exceptional).
* No expense transfers (class 79): the reversals lines no longer mention them.
* Exceptional income and exceptional expenses are one line each (major and
  unusual events only): classes 77 and 67, with the exceptional allowances and
  reversals 687 and 787 (e.g. the derogatory depreciation 6872/7872).

To review
---------

Mappings chosen without an official example, to be confirmed:

* 747 on the line "Operating grants" (Subventions d'exploitation) rather than
  "Other income".
* Former 775 and 675 of the comparative year: with 757 and 657 (other income,
  other expenses); former 7756/6756 (financial assets): on the financial
  disposal lines, as 7671/6671 by their prefix.
* Former 777 of the comparative year: with 747 (operating grants).
* Former 771/671 and 778/678 of the comparative year: on the exceptional lines
  as booked (not restated as operating items).
* Former expense transfers of the comparative year: 791 in other income, 796
  in other interest and similar income, 797 in exceptional income.
* 687 and 787 (exceptional allowances and reversals, incl. the derogatory
  depreciation) in exceptional expenses and income.
* 656/756 (exchange differences on trade receivables and payables): other
  expenses and other income, by their prefix.
* The Bilan keeps its layout (the reform is read as a change of the income
  statement only here).

Settings of a French company
============================

When the module is installed, and for every company loading a French chart of
accounts later, the empty settings are filled from the chart (a value already
set is never changed; an upgrade changes nothing):

* Tax closing: tax payable account 44551 (TVA à décaisser), tax receivable
  account 44567 (crédit de TVA à reporter), the tax due rounded to the euro
  with the rounding on 758 (gain) and 658 (loss).
* Assets (``om_account_asset``): disposals booked gross, the sale price on 757
  and the book value on 657.

CA3 and the tax closing
=======================

The CA3 shows every box in whole euros, as the form asks (the French tax grids
of the localization round each box). **Close Tax Period** on the CA3 opens the
tax closing of the period of the report for the company of the return, as on
the Tax Report (one period, no comparison, accounting managers). The closing
rounds the VAT due or the credit to the euro, the cents going to 758 or 658.
When the closing carries the VAT credit forward, the next CA3 shows that
credit on line 22 (credit carried forward from line 27 of the previous return).
The CA3 computes some boxes from the rounded bases (e.g. 20 % of the rounded
base of line 08), so the VAT due of the form can differ by a euro or two from
the VAT booked on the invoices: the closing books the VAT of the journal items.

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
