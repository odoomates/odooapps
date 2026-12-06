===========================================================
Saudi Arabia - IFRS Financial Statements: user guide
===========================================================

Set up
======

Accounting > Settings > IFRS Financial Statements (the settings of the shared
IFRS Financial Statements module):

* **Framework**: IFRS as endorsed in Saudi Arabia, or IFRS for SMEs as
  endorsed. It names the framework on the statements; the layout is the same.
* **Expenses**: by nature or by function in the Statement of Profit or Loss.
* **Amounts in** (Accounting Reports section of the settings, shared with
  the other dynamic reports): with decimals, units, thousands or millions.
* **Labels**: in the language of the user, or in English and Arabic side by
  side (for example "Cash and cash equivalents / النقد وما في حكمه").

Each report can change the expenses, the unit and the labels for one print.

Open the reports
================

Accounting > Reporting > IFRS Statements (the Saudi statements for a company
on the Saudi chart of accounts):

* **Statement of Financial Position**: choose the date (the end of the fiscal
  year by default). The report shows the amounts at that date and at the end
  of the previous fiscal year.
* **Statement of Profit or Loss and OCI**: choose the period (the fiscal year
  by default). The report shows it and the same period one year earlier.
* **Statement of Cash Flows**: choose the period.
* **Statement of Changes in Equity**: choose the period; the previous year
  comes first, then the period, which starts from the balance at the end of
  the previous year.

Unfold a line to see its accounts; click an amount to open the journal items
behind it. Print to PDF or export to Excel from the report.

Check the mapping
=================

A notice above the reports names the accounts that only their type places
(accounts of a chart of your own, or added to the company and not under an
account of the Saudi chart). Open Accounting > Configuration > IFRS Statement
Mapping:

* **Add Unmapped Accounts** adds a line per such account with the line its
  type gives and the note "to check": change the line where needed.
* Map one account, or every account whose code starts with a prefix (the
  longest prefix wins), to a line. An income or expense account goes to a line
  of the Statement of Profit or Loss, the other accounts to a line of the
  Statement of Financial Position.
* Map your statutory reserve account to "Statutory reserve", and an account of
  remeasurements of the end of service to "Other comprehensive income: not
  reclassified to profit or loss".

What the totals tell
====================

* Total assets equal total equity and liabilities: a notice says it when they
  do not (an account placed on the wrong side).
* The cash at the end of the Statement of Cash Flows equals the cash and cash
  equivalents of the Statement of Financial Position.
* The balance at the end of the Statement of Changes in Equity equals the
  equity of the Statement of Financial Position.

Limits
======

See the README: other comprehensive income kept in the retained earnings,
statutory reserve transfers taken from the retained earnings, the function
analysis, right-of-use assets in investing activities, Gregorian dates.
