=================================================
UAE - IFRS Financial Statements: user guide
=================================================

Set up
======

The statements come from the shared IFRS Financial Statements module with the
GCC layout; this module places the accounts of the UAE chart.

Accounting > Settings > IFRS Financial Statements:

* **Financial Reporting Framework**: IFRS or IFRS for SMEs (printed in the
  title of the statements; the layout is the same).
* **Expenses Presented**: by nature or by function, the default presentation
  of the Statement of Profit or Loss. Each report can switch it.
* **Statement Labels**: in the language of the user, or English and Arabic
  side by side.

The unit of the amounts (with fils, units, thousands or millions) is the
Amounts in setting of the accounting reports. Each report can switch it; the
printed report says how the amounts are rounded.

Open the reports
================

Accounting > Reporting > IFRS Statements:

* **Statement of Financial Position**: choose the date (the end of the
  financial year by default). The report shows the amounts at that date and
  at the end of the previous financial year.
* **Statement of Profit or Loss and OCI**: choose the period (the financial
  year by default). The report shows it and the same period one year earlier.
* **Statement of Cash Flows**: choose the period.
* **Statement of Changes in Equity**: choose the period; the report shows that
  year and the year before.

Options: the presentation of the expenses (Profit or Loss), the unit of the
amounts, posted entries or all entries, the currency of the report and "Hide
empty lines".

Read the figures
================

* Unfold a line to see its accounts. A customer or vendor account can sit on
  both sides: the customers in credit appear as contract liabilities, the
  vendors in debit as advances.
* Click a figure to open the journal items behind it.
* PDF and Excel buttons print the report as shown.

How the accounts are placed
===========================

1. **IFRS Statement Mapping** (Accounting > Configuration): a line per
   account, or per code prefix (the longest prefix wins), and for employee
   benefits, depreciation, cost of goods and other operating expenses the
   function used by the presentation by function. An income or expense
   account goes to a line of the Profit or Loss, any other account to a line
   of the Financial Position.
2. The accounts of the UAE chart of accounts are placed already (for example
   220102 End of Service Provision as employees' end of service benefits,
   603000 as statutory reserve, 440900 Income Tax as income tax expense,
   423800 Advertising as a selling expense).
3. Any other account is placed by its type and named in a notice above the
   report. **Add Unmapped Accounts** in the mapping adds a line for each of
   them with the line of its type: check and change them.

Other comprehensive income
==========================

Map the income or expense accounts of other comprehensive income (a
revaluation surplus, a translation difference) to one of the two "Other
comprehensive income" lines. They are left out of the profit for the year,
shown under other comprehensive income, and kept in the other reserves of the
Statement of Financial Position.

Statement of Changes in Equity
==============================

* Profit for the year: to the retained earnings.
* Other comprehensive income: to the other reserves.
* Issue of share capital: the change of the share capital accounts.
* Dividends: the change of the dividends accounts (605000 Dividends paid).
* Transfers between reserves and other movements: the other changes of the
  equity accounts (a transfer to the statutory reserve, for example).

Corporate tax
=============

The UAE corporate tax return of Odoo Mates reads its accounting schedule
(revenue, accounting income, assets, liabilities, equity) from these
statements.
