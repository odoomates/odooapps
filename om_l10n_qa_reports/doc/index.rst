=====================================================
Qatar - IFRS Financial Statements: user guide
=====================================================

Set up
======

The statements come from the shared IFRS Financial Statements module with the
GCC layout; this module places the accounts of the Qatari chart.

1. Add the accounts the Qatari chart of Odoo does not have, usually the share
   capital and the legal reserve (for example 300200 Share Capital and 300300
   Legal Reserve, of type Equity).
2. Accounting > Configuration > IFRS Statement Mapping: map them to Share
   capital and Legal reserve. **Add Unmapped Accounts** lists every account
   only its type places, to check.
3. Accounting > Settings > IFRS Financial Statements:

   * **Financial Reporting Framework**: IFRS or IFRS for SMEs.
   * **Expenses Presented**: by nature or by function.
   * **Statement Labels**: in the language of the user, or English and Arabic
     side by side.

The unit of the amounts (with dirhams, in riyals, thousands or millions) is
the Amounts in setting of the accounting reports. Each report can switch it.

Open the reports
================

Accounting > Reporting > IFRS Statements:

* **Statement of Financial Position**: the amounts at a date and at the end of
  the previous financial year.
* **Statement of Profit or Loss and OCI**: the period and the same period one
  year earlier.
* **Statement of Cash Flows**: the period, indirect method.
* **Statement of Changes in Equity**: the year and the year before, with the
  legal reserve in its own column.

Unfold a line to see its accounts, click a figure to open the journal items
behind it; PDF and Excel print the report as shown.

Legal reserve
=============

Book the yearly transfer to the legal reserve from the retained earnings to
your legal reserve account: the Statement of Changes in Equity shows it as a
transfer between reserves.

How the accounts are placed
===========================

1. The IFRS Statement Mapping of the company (an account, or a code prefix).
2. The account of the Qatari chart it comes from, or the group it sits under.
3. For an account added to a company on the Qatari chart: the group whose
   code starts its code (1006 for company assets, 5003 for payroll, 500600 to
   500649 finance expenses, 500650 to 500699 income tax).
4. Its type, for any other account: it is named in a notice above the reports.

Have the placement checked by your auditor before you publish the statements.
