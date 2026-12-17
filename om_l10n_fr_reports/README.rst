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
* CA3 destination accounts: VAT refund requested (44583) and similar taxes
  payable (44558) are proposed from the French chart when available. Energy
  excise payable and refund accounts can be configured as required.
* Assets (``om_account_asset``): disposals booked gross, the sale price on 757
  and the book value on 657.

CA3 and the tax closing
=======================

The CA3 shows the amounts of the official form in whole euros.
**Close Tax Period** on the CA3 opens the tax closing of the period of the
report for the company of the return, as on the Tax Report (one period,
no comparison, accounting managers).

The French CA3 closing must be explicitly enabled in the accounting settings
of the company. It is disabled by default, including for existing companies
upgrading the module. When disabled, the generic tax closing remains available.
The French closing is supported for companies without branches.

When enabled, the closing allocates the CA3 amounts to the corresponding accounts:

* Box 26: VAT refund requested (44583).
* Box 27: VAT credit carried forward (44567).
* Box 28: VAT payable (44551).
* Box 29: similar taxes payable (44558).
* Box Z5: energy excise duties payable.
* Box Y5: energy excise refund.

The destination accounts can be reviewed in the tax closing wizard.
Accounts required for non-zero amounts must be configured before closing.
The French closing reconciles the booked tax amounts with the rounded CA3
amounts, using the rounding gain and loss accounts (758 and 658).

The next CA3 shows the VAT credit carried forward in box 22, including an
explicit zero carryover. With French tax closing enabled, a draft return
for the previous period blocks an older credit only if that period has no
posted closing entry. If the closing entry is posted, box 22 keeps the
credit recorded in the books.

VAT return integration
======================

When ``om_account_tax_return`` is installed, the dynamic CA3 report can use
the figures of a matching computed tax return for the same company, report
and exact period:

Three data sources are available:

* **Automatic** (default): for a matching draft return, adjustments and
  manual input overrides are applied to the current accounting figures.
  For a filed return, the stored input figures are used.
  Without a matching return, the report uses accounting figures.
* **Accounting**: the figures are calculated from accounting entries and
  tax grids, without the current return's adjustments or manual overrides.
* **VAT Return**: the stored input figures of the matching computed or filed
  return are used. A matching return is required.

Return-based figures require posted entries without a journal filter.
The report identifies its data source and, where applicable, the name
and status of the return. The source selection is for reporting only:
it does not modify the return or the tax closing workflow.

When closing a period from the dynamic CA3 report, a matching tax return
is used for the closing workflow. Its figures are used for the allocation
of VAT refunds and credits, and the generated closing entry is linked to
that return. The closing covers the entire period, not just the journals
selected in the report.

If a matching return has not been computed, or several returns match the
period, the closing is blocked. When ``om_l10n_fr_tax_return`` is installed,
its French CA3 credit allocation consistency checks also apply.

The CA3 is an aid to completing form 3310-CA3 on impots.gouv.fr. No return
or refund application is submitted electronically by this module.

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

Co-authors
----------

* Joachim Buron Pilâtre, jbpilatre@gmail.com
* Odoo Mates, odoomates@gmail.com

Maintainer
----------

* Odoo Mates, odoomates@gmail.com

The French localization for Odoo Community is a collaborative
project covering French accounting requirements, financial
reporting, VAT returns, FEC, functional testing and ongoing
improvements.
